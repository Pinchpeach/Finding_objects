"""The Find objects window (app/qt_finder.py, 2.73.0): results shown in the main window, searches of the sky with a
stand-in worker process, and what happens when a target or a run fails or is cancelled."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "app"))
pytest.importorskip("PySide6")
from PySide6.QtCore import QEventLoop, QSettings, Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import qt_app  # noqa: E402
import qt_finder  # noqa: E402

# Stand-in for `pipeline.py --work … --ra … --dec … --radius …`: one quasar per degree of RA next to a shared one.
WORKER = """
import json, sys, time, pathlib
a = sys.argv[1:]
arg = lambda k: a[a.index(k) + 1]
work, ra = pathlib.Path(arg("--work")), float(arg("--ra"))
work.mkdir(parents=True, exist_ok=True)
(work / "args.txt").write_text(" ".join(a))
print("[gaia_dr3] ok", flush=True)
if ra == 66:
    sys.exit(3)
if ra == 77:
    (work / "classified_objects.csv").write_text("")
    sys.exit(0)
if ra == 99:
    time.sleep(60)
failed = {"collector": "vlass", "catalog": "VLASS", "status": "timeout", "impact": "x", "key": False}
cov = {"known": True, "attempted": 2, "failed": [failed], "key_failed": False, "raw_dir": str(work / "raw")}
(work / "catalog_coverage.json").write_text(json.dumps(cov))
(work / "classified_objects.csv").write_text(
    "run_archives_status,object_id,designation,ra,dec,primary_class,p_qso,catalogs,std_mag__ls_r,allwise__W1mag,allwise__e_W1mag\\n"
    f"complete,OBJ1,Q{ra:g},{ra},1,QSO,0.9,AllWISE|NED,{20 + ra / 10},15,0.1\\n"
    f"complete,OBJ2,Shared,5,1,QSO,0.8,AllWISE,19,14,0.1\\n"
    f"complete,OBJ3,NoMag{ra:g},{ra},1,QSO,0.8,Gaia DR3,,,\\n"
    f"complete,OBJ4,Star{ra:g},{ra},1,STAR,0.1,Gaia DR3,15,,\\n"
)
"""


@pytest.fixture
def window(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("FINDING_OBJECTS_LOG", str(tmp_path / "l.log"))
    monkeypatch.setenv("FINDING_OBJECTS_BOOKMARKS", str(tmp_path / "b.json"))
    script = tmp_path / "worker.py"
    script.write_text(WORKER)
    monkeypatch.setattr(qt_app, "worker_command", lambda: (sys.executable, [str(script)]))
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat)
    monkeypatch.setattr(qt_app, "QSettings", lambda *a: settings)
    w = qt_app.MainWindow()
    w.show_finder()
    w.finder.txt_folder.setText(str(tmp_path / "found"))
    yield w
    w.close()
    w.deleteLater()
    app.processEvents()


def _run(f, during=None, ms=30000):
    """Press "Find and save" and wait for the end; the file, or None."""
    out, loop = [], QEventLoop()
    done = lambda path: (out.append(path), loop.quit())
    f.finished_search.connect(done)
    QTimer.singleShot(0, f.start)
    if during is not None:
        QTimer.singleShot(during[0], during[1])
    QTimer.singleShot(ms, loop.quit)
    loop.exec()
    f.finished_search.disconnect(done)
    assert out, "the search did not end: " + f.lbl_result.text()
    assert not f._waiting and f._plan is None and f.btn_find.isEnabled() and not f.btn_cancel.isEnabled()
    return out[0]


def _tick(f, *names):
    for i in range(f.lst_sets.count()):
        item = f.lst_sets.item(i)
        item.setCheckState(Qt.Checked if item.data(Qt.UserRole) in names else Qt.Unchecked)


def _results(path):
    pd.DataFrame(
        {
            "object_id": ["OBJ1", "OBJ2", "OBJ3", "OBJ4"],
            "designation": ["A", "B", "C", "D"],
            "ra": [1.0, 2.0, 3.0, 4.0],
            "dec": [1.0, 1.0, 1.0, 1.0],
            "primary_class": ["QSO", "QSO", "QSO", "STAR"],
            "p_qso": [0.9, 0.95, 0.7, 0.0],
            "catalogs": ["Gaia DR3|AllWISE", "AllWISE", "Gaia DR3", "Gaia DR3"],
            "std_mag__ls_r": [20.0, 18.0, None, 15.0],
            "allwise__W1mag": [15.0, 14.0, None, None],
            "allwise__e_W1mag": [0.1, 0.1, None, None],
            "gaia_dr3__source_id": ["3902903753300361600", None, "7", "8"],
        }
    ).to_csv(path, index=False)
    return path


def test_find_sort_and_save_in_the_shown_results(window, tmp_path, monkeypatch):
    f = window.finder
    assert f.rb_sky.isChecked() and f.lst_sets.count() == len(qt_finder.fo.DATASETS)  # nothing is open yet
    chosen = iter([("", ""), (str(_results(tmp_path / "r.csv")), "")])
    monkeypatch.setattr(qt_app.QFileDialog, "getOpenFileName", lambda *a: next(chosen))
    f.btn_open.click()
    assert f.rb_sky.isChecked()  # the file dialog was closed
    f.btn_open.click()
    assert f.rb_shown.isChecked()
    assert [f.lst_sets.item(i).text() for i in range(f.lst_sets.count())] == ["Gaia DR3  (3)", "AllWISE  (2)"]
    f.txt_what.setText("QSO, r < 21")
    _tick(f, "AllWISE")
    f._preview()
    assert "Class is QSO; r magnitude (AB) < 21" in f.lbl_read.text() and "\n2 objects" in f.lbl_read.text()
    assert "1 more cannot be judged: no measurement of r magnitude (AB)." in f.lbl_read.text()
    f.cmb_sort.set_name("r")
    path = _run(f)
    tab = pd.read_csv(path)
    assert path.parent == tmp_path / "found" and path.name.startswith("QSO_r_lt_21_")
    assert list(tab.designation) == ["B", "A"] and list(tab.r) == [18.0, 20.0]
    assert "allwise__W1mag" in tab and "gaia_dr3__source_id" not in tab and "search_target" not in tab
    assert "2 objects saved, sorted by r magnitude (AB), low to high" in f.lbl_result.text()
    assert "find objects: Class is QSO" in window.applog.read_tail()
    # the list shows the file: its order, with the value that was asked for
    m = f.model
    assert [m.column_name(i) for i in range(3)] == ["designation", "primary_class", "r"]
    names = [m.column_name(i) for i in range(m.columnCount())]
    assert len(names) == len(set(names))  # r is both a condition and the order: one column
    assert [m.data(m.index(i, 0)) for i in range(m.rowCount())] == ["B", "A"]
    f._open_object(m.index(1, 0))
    assert window.selected_row()["designation"] == "A"
    f.cmb_dir.setCurrentIndex(1)
    assert list(pd.read_csv(_run(f)).designation) == ["A", "B"]
    f.chk_all_sets.setChecked(True)
    f.txt_what.setText("")
    _tick(f, "AllWISE", "Gaia DR3")
    tab = pd.read_csv(_run(f), dtype=str)
    assert list(tab.designation) == ["A"] and tab.gaia_dr3__source_id[0] == "3902903753300361600"


def test_no_match_and_unreadable_conditions_write_nothing(window, tmp_path):
    f = window.finder
    assert window.load_results(_results(tmp_path / "r.csv"))
    f.rb_shown.setChecked(True)
    f.txt_what.setText("GALAXY")
    assert _run(f) is None and "No object fulfils" in f.lbl_result.text()
    f.txt_what.setText("redshfit > 2")
    f._preview()
    assert "Did you mean redshift" in f.lbl_read.text()
    f.start()
    assert "Did you mean redshift" in f.lbl_result.text() and f._plan is None
    f.txt_what.setText("QSO")
    f.cmb_sort.set_name("nonsense")
    f.start()
    assert 'no field "nonsense"' in f.lbl_result.text()
    f.cmb_sort.set_name("r")
    (tmp_path / "found").write_text("a file, not a folder")
    assert (
        _run(f) is None and "could not be written" in f.lbl_result.text() and "3 objects found" in f.lbl_result.text()
    )


def test_searches_every_target_and_saves_one_file(window, tmp_path, monkeypatch):
    f = window.finder
    monkeypatch.setattr(
        "astropy.coordinates.SkyCoord.from_name",
        lambda name: __import__("astropy.coordinates").coordinates.SkyCoord(30, -2, unit="deg"),
    )
    window.sp_minconf.setValue(0.6)
    f.rb_sky.setChecked(True)
    f.txt_targets.setPlainText("10 +1\nM 31\n\n66 +1\n10 +1\n")
    f.sp_radius.setValue(2.5)
    f.txt_what.setText("QSO, r < 30")
    f.cmb_sort.set_name("r")
    f.cmb_dir.setCurrentIndex(1)
    _tick(f, "AllWISE")
    path = _run(f)
    tab = pd.read_csv(path)
    assert list(tab.designation) == ["Q30", "Q10", "Shared"]  # faintest first; the shared one once
    assert list(tab.search_target) == ["M 31", "10 +1", "10 +1"]
    assert list(tab.r) == [23, 21, 19] and "allwise__W1mag" in tab
    text = f.lbl_result.text()
    assert "3 objects saved" in text and "2 more cannot be judged" in text
    assert "listed once: 1." in text and "The search of 66 +1 failed" in text
    assert text.count("VLASS") == 1 and "⚠ 10 +1, M 31: " in text  # an archive that did not answer: said once
    runs = {p.parent.name: p.read_text() for p in (tmp_path / "found" / "searches").glob("*/args.txt")}
    assert set(runs) == {"10_+1_r2.5arcmin", "M_31_r2.5arcmin", "66_+1_r2.5arcmin"}
    args = runs["M_31_r2.5arcmin"]
    assert "--ra 30.0000000 --dec -2.0000000 --radius 2.500000" in args and "--min-confidence 0.60" in args
    f._open_object(f.model.index(1, 0))  # an object of the first target, while the last search is shown
    assert window.selected_row()["designation"] == "Q10"
    assert window.results_path.parent.name == "10_+1_r2.5arcmin"


def test_an_unknown_name_is_reported_before_any_search(window, tmp_path, monkeypatch):
    def unknown(name):
        raise ValueError("Unable to find coordinates")

    monkeypatch.setattr("astropy.coordinates.SkyCoord.from_name", unknown)
    f = window.finder
    f.txt_targets.setPlainText("10 +1\nM 331")
    assert _run(f) is None
    assert "M 331" in f.lbl_result.text() and "Nothing was searched" in f.lbl_result.text()
    assert not (tmp_path / "found").exists() and not window.busy()


@pytest.mark.parametrize("where", ["finder", "main window"])
def test_cancel_stops_all_targets(window, tmp_path, where):
    f = window.finder
    f.txt_targets.setPlainText("99 +1\n10 +1")
    assert _run(f, during=(1500, f.cancel if where == "finder" else window.cancel_run)) is None
    assert "Cancelled" in f.lbl_result.text() and not window.busy()
    QApplication.processEvents()
    assert not (tmp_path / "found" / "searches" / "10_+1_r3arcmin").exists()  # the next target was not started
    assert not list((tmp_path / "found").glob("*.csv"))


def test_unreadable_results_of_a_run_are_a_failed_search(window, monkeypatch):
    """The results of the target before must not be taken for those of this one."""
    monkeypatch.setattr(qt_app.QMessageBox, "warning", lambda *a: None)
    f = window.finder
    f.txt_targets.setPlainText("10 +1\n77 +1")
    f.txt_what.setText("STAR")
    tab = pd.read_csv(_run(f))
    assert list(tab.designation) == ["Star10"] and "The search of 77 +1 failed" in f.lbl_result.text()
    assert "listed once" not in f.lbl_result.text()


def test_a_run_of_the_main_window_that_ends_while_a_name_is_looked_up(window, tmp_path, monkeypatch):
    held = []
    monkeypatch.setattr(qt_finder.QThreadPool, "globalInstance", lambda: type("P", (), {"start": held.append}))
    window.sp_minconf.setValue(0.7)
    assert window.pipeline_args()[-2:] == ["--min-confidence", "0.70"]  # one list of options for every run
    f = window.finder
    f.txt_targets.setPlainText("M 31")
    f.txt_what.setText("STAR")
    f.start()
    assert len(held) == 1 and "Looking up M 31" in f.lbl_result.text()
    window.runProgress.emit(0.5, "stage 3")
    window.runFinished.emit(tmp_path / "other.csv", False)
    for _ in range(3):
        QApplication.processEvents()
    assert "Looking up M 31" in f.lbl_result.text() and f._plan is not None
    f.cancel()
    assert "Cancelled" in f.lbl_result.text() and f._plan is None
    f._resolved(1, 10.0, 1.0, "M 31")  # the answer that comes after the cancel
    assert not window.busy() and f._plan is None
    # … or even after the next search was started: that one must not begin again
    f.txt_targets.setPlainText("10 +1")
    assert _run(f, during=(1, lambda: f._resolved(1, 10.0, 1.0, "M 31"))) is not None
    assert "Stopped" not in f.lbl_result.text()


def test_runs_of_the_main_window_are_left_alone(window, tmp_path):
    f = window.finder
    loop = QEventLoop()
    window.runFinished.connect(lambda *_: loop.quit())
    window.start_search(10, 1, 3, tmp_path / "own")
    f.txt_targets.setPlainText("20 +1")
    f.start()
    assert "main window is running a search" in f.lbl_result.text() and f._plan is None
    QTimer.singleShot(30000, loop.quit)
    loop.exec()
    assert window.results_path == tmp_path / "own" / "classified_objects.csv"
    assert not (tmp_path / "found").exists() and f.model.rowCount() == 0


def test_the_row_that_writes_conditions(window):
    f = window.finder
    f.cmb_field.set_name("class")
    assert f.cmb_op.currentText() == "="
    f.txt_value.setText("QSO")
    f._add()
    f.cmb_field.set_name("r")
    assert f.cmb_op.currentText() == "<"
    f.txt_value.setText("21")
    f._add()
    f._add()  # no value: nothing is added
    f.cmb_field.set_name("sub-class")
    assert f.cmb_op.currentText() == "contains"
    f.cmb_field.set_name("high confidence")
    f._add()
    assert f.txt_what.text() == "class = QSO, r < 21, high confidence"
    assert "Finds: Class is QSO; r magnitude (AB) < 21; High confidence" in (f._preview(), f.lbl_read.text())[1]
    for text, name in qt_finder.field_choices():  # everything the lists offer can be used
        assert qt_finder.fo.find_field(name), text


def test_entries_are_kept_for_the_next_time(window, tmp_path):
    f = window.finder
    f.txt_what.setText("STAR, G < 12")
    f.txt_targets.setPlainText("M 31\nM 33")
    f.sp_radius.setValue(4.5)
    f.cmb_sort.set_name("BP-RP")
    f.cmb_dir.setCurrentIndex(1)
    _tick(f, "Gaia DR3", "NED")
    f.save_settings()
    g = qt_finder.FindWindow(window)
    assert (g.txt_what.text(), g.txt_targets.toPlainText()) == ("STAR, G < 12", "M 31\nM 33")
    assert g.sp_radius.value() == 4.5 and g.cmb_sort.name() == "BP-RP" and g.cmb_dir.currentIndex() == 1
    assert g.datasets() == ["Gaia DR3", "NED"] and g.txt_folder.text() == str(tmp_path / "found")
    g.deleteLater()
