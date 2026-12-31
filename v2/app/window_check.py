"""Self-check of the windows (2.73.1): does this build open its main window, and does "Find objects" find and save?

    FindingObjects --window-check RESULTS.csv OUT_FOLDER      # the frozen build
    python v2/app/qt_app.py --window-check RESULTS.csv OUT_FOLDER

``--pipeline`` and ``--display-check`` never import Qt, so a build whose Qt libraries do not load passed both: the Linux build of 2.73.0 carried the
build system's libglib, which needs glibc 2.43, and no window opened on Ubuntu 24.04.  Opens RESULTS (a ``classified_objects.csv``) in the main window,
finds ``CONDITIONS`` with the Find objects window and saves them; OUT_FOLDER gets the CSV and ``window_check.json``.  No network.  The person's
settings are not written.  ``QT_QPA_PLATFORM`` chooses the display, as for the app (``offscreen`` needs none).
"""

from __future__ import annotations

import json
from pathlib import Path

CONDITIONS = "GALAXY"


def run(app, w, results: Path, out: Path) -> dict:
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QMessageBox

    def refuse(parent, title, text, *args):  # a message box would wait for a click that never comes
        raise RuntimeError(f"{title}: {text}")

    for kind in ("critical", "warning", "information", "question"):
        setattr(QMessageBox, kind, staticmethod(refuse))
    out.mkdir(parents=True, exist_ok=True)
    w.settings = QSettings(str(out / "settings.ini"), QSettings.Format.IniFormat)
    w.show()
    app.processEvents()
    if not w.load_results(results):
        raise RuntimeError(f"the main window did not open {results}")
    w.show_finder()
    f = w.finder
    f.rb_shown.setChecked(True)
    f.txt_what.setText(CONDITIONS)
    f.txt_folder.setText(str(out))
    f.start()
    app.processEvents()
    if f.saved is None:
        raise RuntimeError(f"Find objects saved nothing: {f.lbl_result.text()}")
    return {
        "platform": app.platformName(),
        "windows": [bool(w.isVisible()), bool(f.isVisible())],
        "conditions": CONDITIONS,
        "n_shown": int(f.model.rowCount()),
        "file": f.saved.name,
    }


def main(window_class, argv: list[str]) -> int:
    from PySide6.QtWidgets import QApplication

    if len(argv) != 2:
        print("usage: --window-check RESULTS.csv OUT_FOLDER")
        return 2
    app = QApplication([])
    results, out = Path(argv[0]), Path(argv[1])
    w = window_class()
    res = run(app, w, results, out)
    w.close()  # and an end as in qt_app.main: leaving the process with open windows crashed on Windows (0xC0000005 in the first build with this check)
    w.deleteLater()
    app.processEvents()
    (out / "window_check.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(f"window check ({res['platform']}): both windows open, {res['n_shown']} objects found and saved")
    return 0
