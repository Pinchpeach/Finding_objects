# PyInstaller spec for the Finding Objects desktop app (one-folder build).
#
#   pyinstaller v2/app/packaging/finding_objects.spec --noconfirm
#
# The pipeline loads its stages by file path (importlib), so the v2 source tree
# is bundled as data under <bundle>/v2 (app_paths.v2_root() finds it via
# sys._MEIPASS), and every third-party package those files import is listed
# as a hidden import: PyInstaller's analysis only follows the entry script.
# Runtime packages: pandas, numpy, astropy, astroquery, pyvo, requests,
# PySide6.  scikit-learn / joblib are used only by training and validation
# scripts and are excluded.
import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

SPEC_DIR = Path(SPECPATH)
V2 = SPEC_DIR.parents[1]
ENTRY = str(V2 / "app" / "qt_app.py")
COMMAND = str(V2 / "find.py")  # 2.74.0: the command for other programs, a second program in the same folder

# v2 tree as data: only what the app and pipeline read at run time.
INCLUDE_DIRS = ("app", "Get_data", "Preprocess", "Classifier")
# Every top-level module: pipeline.py loads its post-processing steps by file
# path, and a hand-kept list missed detection_quality.py and the modules added
# after it (2.30.0-2.36.0), so the frozen pipeline stopped at that step.
INCLUDE_FILES = tuple(sorted(p.name for p in V2.glob("*.py"))) + ("VERSION", "CHANGELOG.md")
SKIP_PARTS = {"__pycache__", "tests", "packaging"}
datas = []
for d in INCLUDE_DIRS:
    for path in (V2 / d).rglob("*"):
        if path.is_file() and not (SKIP_PARTS & set(path.relative_to(V2).parts)):
            datas.append((str(path), str(Path("v2") / path.relative_to(V2).parent)))
for f in INCLUDE_FILES:
    datas.append((str(V2 / f), "v2"))
# Licence texts travel with the binary (MIT for this code; LGPLv3 notice for
# the bundled Qt / PySide6 shared libraries and the other components).
for f in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
    datas.append((str(V2.parent / f), "."))

datas += collect_data_files("astroquery")
datas += collect_data_files("pyvo")
datas += collect_data_files("astropy", includes=["**/*.cfg", "**/*.dat", "**/*.txt", "**/*.json",
                                                  "**/*.csv", "**/*.ecsv", "**/data/**"])

hiddenimports = (collect_submodules("astroquery", filter=lambda n: ".tests" not in n)
                 + collect_submodules("pyvo", filter=lambda n: ".tests" not in n)
                 + ["astropy.coordinates", "astropy.units", "astropy.table", "astropy.io.votable",
                    "astropy.io.fits", "astropy.time", "pandas", "numpy", "requests",
                    "html5lib", "bs4", "keyring", "keyring.backends"])
# 2.69.1: the compiled module of the pipeline (v2/native, Rust; Preprocess/table_io.py imports it at run time by name,
# which the analysis of the entry script cannot see).  Optional: a build without it falls back to pandas.
try:
    import fo_native  # noqa: F401

    hiddenimports.append("fo_native")
except ImportError:
    print("finding_objects.spec: fo_native is not installed; the bundle writes its tables with pandas")

a = Analysis(
    [ENTRY, COMMAND],
    pathex=[str(V2 / "app"), str(V2)],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["sklearn", "joblib", "tkinter", "matplotlib", "pytest", "IPython"],
    noarchive=False,
)
pyz = PYZ(a.pure)


def scripts_of(entry):
    """The start scripts of one of the two programs (PyInstaller's own ones, then its entry)."""
    other = {Path(p).stem for p in (ENTRY, COMMAND)} - {Path(entry).stem}
    return [t for t in a.scripts if t[0] not in other]


exe = EXE(
    pyz,
    scripts_of(ENTRY),
    [],
    exclude_binaries=True,
    name="FindingObjects",
    console=False,          # GUI; the --pipeline worker restores stdout itself (qt_app._worker_stdio)
    disable_windowed_traceback=False,
)
# A program of its own and not an option of the app: on Windows a windowed program has no standard output in a command window and the
# shell does not wait for it.  Both share the libraries in _internal; the second copy of the Python modules costs about 25 MB.
command = EXE(
    pyz,
    scripts_of(COMMAND),
    [],
    exclude_binaries=True,
    name="find-objects",
    console=True,
)
coll = COLLECT(exe, command, a.binaries, a.datas, name="FindingObjects")
