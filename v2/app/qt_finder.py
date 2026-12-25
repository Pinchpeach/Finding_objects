"""Find objects window (2.73.0): say what to look for and which catalogues to keep, get a sorted CSV file.

One pass: look in the results shown in the main window, or search the sky around one or more targets -> keep the
objects that fulfil the typed conditions -> sort -> save a CSV file into the chosen folder.  What the conditions mean
is find_objects.py; the searches are the main window's own runs, one target after the other, with its options.

The conditions are one line of text instead of a form with a box per quantity: the results have some 2,800 columns, so
a form could offer only a few of them, and a typed line can be read, copied and repeated.  The row under it writes
conditions for users who do not know the names, and the line below says how the text was understood.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from PySide6.QtCore import QSettings, Qt, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QSplitter,
    QTableView,
    QVBoxLayout,
    QWidget,
)

import find_objects as fo
from qt_models import DataFrameModel
from qt_position import NameResolver, parse_coordinates

# Colours used in published selections, offered next to the single fields; any other pair can be typed.
COLOURS = ("g-r", "r-z", "BP-RP", "J-K", "W1-W2", "W2-W3")
OPERATORS = ("<", "<=", ">", ">=", "=", "!=", "contains")
EXAMPLE = "QSO, r < 21, P(QSO) > 0.9"
MAX_RADIUS_ARCMIN = 30.0  # = qt_app.MAX_QUERY_ARCMIN, the largest cone the collectors were exercised with


def field_choices() -> list[tuple[str, str]]:
    """(shown text, field name) of the fields offered in the lists."""
    both = [*fo.FIELDS.values(), *fo.BANDS.values(), *(fo.find_field(c) for c in COLOURS)]
    names = {"z": "zmag"}  # "z" alone is refused: it can also be the redshift
    out = []
    for f in both:
        name = names.get(f.key, f.key)
        out.append((name if f.label.lower() == name.lower() else f"{name}  –  {f.label}", name))
    return out


class _FieldBox(QComboBox):
    """The offered fields; any other results column can be typed."""

    def __init__(self):
        super().__init__()
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)
        self.setMaxVisibleItems(24)
        for text, name in field_choices():
            self.addItem(text, name)
        self.setMinimumContentsLength(24)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)

    def name(self) -> str:
        i = self.findText(self.currentText())
        return self.itemData(i) if i >= 0 else self.currentText().strip()

    def set_name(self, name: str):
        i = self.findData(name)
        if i >= 0:
            self.setCurrentIndex(i)
        else:
            self.setEditText(name)


class FindWindow(QDialog):
    finished_search = Signal(object)  # the file written, or None

    def __init__(self, main):
        super().__init__(main, Qt.Window)
        self.main = main
        self.setWindowTitle("Find objects")
        self.resize(1180, 820)
        self._ticked: set[str] = set()
        self._targets: list[tuple[str, float | None, float | None]] = []  # of the search that is running
        self._plan: dict | None = None  # what the running search looks for; None when idle
        self._n = 0  # the target that is being searched
        self._waiting = False  # the run in the main window is ours
        self._request = 0
        self._sources: dict[str | None, Path] = {}  # target -> results file of the found objects
        self.saved: Path | None = None
        self._build()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._preview)
        for signal in (
            self.txt_what.textChanged,
            self.chk_parts.toggled,
            self.chk_lit.toggled,
            self.chk_all_sets.toggled,
            self.lst_sets.itemChanged,
            self.main.model.modelReset,
        ):
            signal.connect(self._timer.start)
        self.main.model.modelReset.connect(self._results_changed)
        self.rb_shown.toggled.connect(self._mode_changed)
        self.main.runFinished.connect(self._run_finished)
        self.main.runProgress.connect(self._run_progress)
        self._restore()
        self._field_changed()
        self._mode_changed()

    # ------------------------------------------------------------ layout
    def _build(self):
        lay = QVBoxLayout(self)
        split = QSplitter(Qt.Horizontal)
        lay.addWidget(split, 1)
        form = QWidget()
        left = QVBoxLayout(form)
        left.setContentsMargins(0, 0, 6, 0)

        where = QGroupBox("1. Where to look")
        w = QVBoxLayout(where)
        row = QHBoxLayout()
        self.rb_shown = QRadioButton("Results shown in the main window")
        self.btn_open = QPushButton("Open results…")
        row.addWidget(self.rb_shown, 1)
        row.addWidget(self.btn_open)
        w.addLayout(row)
        self.lbl_shown = QLabel("")
        self.lbl_shown.setStyleSheet("color: gray; margin-left: 20px;")
        self.lbl_shown.setWordWrap(True)
        w.addWidget(self.lbl_shown)
        self.rb_sky = QRadioButton("Search the sky around these targets (one per line)")
        w.addWidget(self.rb_sky)
        self.txt_targets = QPlainTextEdit()
        self.txt_targets.setPlaceholderText("NGC 4522\n188.4155 +9.1751\n12:33:39.7 +09:10:30")
        self.txt_targets.setToolTip(
            "Object names (resolved with CDS Sesame) or coordinates; searched one after the other"
        )
        self.txt_targets.setMaximumHeight(72)
        w.addWidget(self.txt_targets)
        row = QHBoxLayout()
        row.addWidget(QLabel("Radius"))
        self.sp_radius = QDoubleSpinBox()
        self.sp_radius.setDecimals(2)
        self.sp_radius.setRange(0.05, MAX_RADIUS_ARCMIN)
        self.sp_radius.setValue(3.0)
        self.sp_radius.setSuffix(" arcmin")
        row.addWidget(self.sp_radius)
        row.addStretch(1)
        w.addLayout(row)
        left.addWidget(where)

        what = QGroupBox("2. What to find")
        w = QVBoxLayout(what)
        self.txt_what = QLineEdit()
        self.txt_what.setPlaceholderText(EXAMPLE)
        self.txt_what.setClearButtonEnabled(True)
        self.txt_what.setToolTip(
            "Conditions separated by commas; all of them must hold.\n"
            "  QSO, r < 21, P(QSO) > 0.9\n"
            "  white dwarf, 15 < G < 19\n"
            "  QSO or GALAXY, W1-W2 > 0.8, redshift 0.5 .. 1.5\n"
            "Any column of the results can be used: gaia_dr3__ruwe < 1.4\n"
            "Empty: every object."
        )
        w.addWidget(self.txt_what)
        row = QHBoxLayout()
        self.cmb_field, self.cmb_op, self.txt_value = _FieldBox(), QComboBox(), QLineEdit()
        self.cmb_op.addItems(OPERATORS)
        self.txt_value.setPlaceholderText("value")
        self.txt_value.setMaximumWidth(110)
        self.btn_add = QPushButton("Add")
        for x in (self.cmb_field, self.cmb_op, self.txt_value, self.btn_add):
            row.addWidget(x, 1 if x is self.cmb_field else 0)
        w.addLayout(row)
        self.lbl_read = QLabel("")
        self.lbl_read.setWordWrap(True)
        self.lbl_read.setTextInteractionFlags(Qt.TextSelectableByMouse)
        w.addWidget(self.lbl_read)
        row = QHBoxLayout()
        self.chk_parts = QCheckBox("Include galaxy parts")
        self.chk_lit = QCheckBox("Include literature-only")
        self.chk_parts.setToolTip("Detections inside a large galaxy that belong to that galaxy")
        self.chk_lit.setToolTip("Entries known only from NED / SIMBAD, with no detection in the collected surveys")
        row.addWidget(self.chk_parts)
        row.addWidget(self.chk_lit)
        row.addStretch(1)
        w.addLayout(row)
        left.addWidget(what)

        sets = QGroupBox("3. Datasets to put in the file")
        w = QVBoxLayout(sets)
        self.lst_sets = QListWidget()
        self.lst_sets.setSelectionMode(QAbstractItemView.NoSelection)
        self.lst_sets.setMinimumHeight(110)
        w.addWidget(self.lst_sets, 1)
        self.chk_all_sets = QCheckBox("Only objects seen in every ticked dataset")
        w.addWidget(self.chk_all_sets)
        note = QLabel("Name, position, class, probabilities, magnitude and the values you ask for are always saved.")
        note.setStyleSheet("color: gray;")
        note.setWordWrap(True)
        w.addWidget(note)
        left.addWidget(sets, 1)

        out = QGroupBox("4. Sort and save")
        w = QVBoxLayout(out)
        row = QHBoxLayout()
        row.addWidget(QLabel("Sort by"))
        self.cmb_sort = _FieldBox()
        self.cmb_dir = QComboBox()
        self.cmb_dir.addItems(["Low to high", "High to low"])
        row.addWidget(self.cmb_sort, 1)
        row.addWidget(self.cmb_dir)
        w.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("Folder"))
        self.txt_folder = QLineEdit()
        self.txt_folder.setToolTip("The file name is made from the conditions, the date and the time")
        self.btn_folder = QPushButton("…")
        row.addWidget(self.txt_folder, 1)
        row.addWidget(self.btn_folder)
        w.addLayout(row)
        left.addWidget(out)

        row = QHBoxLayout()
        self.btn_find = QPushButton("Find and save")
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setEnabled(False)
        row.addWidget(self.btn_find, 1)
        row.addWidget(self.btn_cancel)
        left.addLayout(row)
        split.addWidget(form)

        found = QWidget()
        right = QVBoxLayout(found)
        right.setContentsMargins(6, 0, 0, 0)
        row = QHBoxLayout()
        self.lbl_result = QLabel("Found objects are listed here.")
        self.lbl_result.setWordWrap(True)
        self.lbl_result.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.btn_show = QPushButton("Open folder")
        self.btn_show.setVisible(False)
        row.addWidget(self.lbl_result, 1)
        row.addWidget(self.btn_show, 0, Qt.AlignTop)
        right.addLayout(row)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setVisible(False)
        right.addWidget(self.progress)
        self.model = DataFrameModel(parent=self)
        self.table = QTableView()
        self.table.setModel(self.model)  # no sorting here: the order is the order of the file
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setResizeContentsPrecision(100)  # 9,000 rows: 1 s instead of 6 (1,000 by default)
        self.table.setToolTip("Double-click an object to see it in the main window")
        right.addWidget(self.table, 1)
        split.addWidget(found)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([500, 680])

        self.btn_open.clicked.connect(self._open_results)
        self.btn_add.clicked.connect(self._add)
        self.cmb_field.currentTextChanged.connect(self._field_changed)
        self.txt_value.returnPressed.connect(self._add)
        self.btn_folder.clicked.connect(self._pick_folder)
        self.btn_find.clicked.connect(self.start)
        self.btn_cancel.clicked.connect(self.cancel)
        self.btn_show.clicked.connect(self._open_folder)
        self.table.doubleClicked.connect(self._open_object)
        self.lst_sets.itemChanged.connect(self._tick_changed)
        self.txt_what.returnPressed.connect(self.start)
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)  # Return in "value" adds the condition and must not press a button as well

    # ------------------------------------------------------------ inputs
    def _open_results(self):
        before = self._shown()
        self.main._open_results()
        if self._shown() is not before:  # not when the file dialog was closed
            self.rb_shown.setChecked(True)

    def _shown(self) -> pd.DataFrame:
        return self.main.model.frame()

    def _columns(self):
        """Columns that can be named: of the shown results, or for a new search the ones every result has."""
        shown = self._shown().columns
        return shown if self.rb_shown.isChecked() else [*fo._summary().COLUMNS, *shown]

    def _mode_changed(self, *_):
        sky = self.rb_sky.isChecked()
        self.txt_targets.setEnabled(sky)
        self.sp_radius.setEnabled(sky)
        self._results_changed()
        self._preview()

    def _results_changed(self):
        df, path = self._shown(), self.main.results_path
        self.lbl_shown.setText(f"{len(df):,} entries" if len(df) else "No results are open.")
        if len(df) and path is not None:
            self.lbl_shown.setToolTip(str(path))
        counts = fo.dataset_counts(df) if self.rb_shown.isChecked() else {}
        names = list(counts) if self.rb_shown.isChecked() else list(fo.DATASETS)
        self.lst_sets.blockSignals(True)
        self.lst_sets.clear()
        for name in names:
            item = QListWidgetItem(f"{name}  ({counts[name]:,})" if counts else name)
            item.setData(Qt.UserRole, name)
            item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if name in self._ticked else Qt.Unchecked)
            self.lst_sets.addItem(item)
        self.lst_sets.blockSignals(False)

    def _tick_changed(self, item):
        (self._ticked.add if item.checkState() == Qt.Checked else self._ticked.discard)(item.data(Qt.UserRole))

    def datasets(self) -> list[str]:
        """The ticked catalogues that are in the list now (others stay ticked for a search that has them)."""
        items = (self.lst_sets.item(i) for i in range(self.lst_sets.count()))
        return [i.data(Qt.UserRole) for i in items if i.checkState() == Qt.Checked]

    def _field_changed(self, *_):
        """The comparison that fits the field: a class is equal to something, a magnitude is below something."""
        f = {**fo.FIELDS, **fo.BANDS}.get(self.cmb_field.name())
        text = f is not None and f.kind == "text"
        if text or self.cmb_op.currentText() in ("=", "contains"):
            self.cmb_op.setCurrentText(("=" if f in (fo.CLASS, fo.FIELDS["status"]) else "contains") if text else "<")
        self.cmb_op.setEnabled(f is not fo.HIGH)
        self.txt_value.setEnabled(f is not fo.HIGH)

    def _add(self):
        value = self.txt_value.text().strip()
        field = self.cmb_field.name()
        flag = field == fo.HIGH.key
        if not flag and not value:
            self.txt_value.setFocus()
            return
        new = field if flag else f"{field} {self.cmb_op.currentText()} {value}"
        old = self.txt_what.text().strip().rstrip(",")
        self.txt_what.setText(f"{old}, {new}" if old else new)
        self.txt_value.clear()

    def _pick_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Folder for the CSV files", self.txt_folder.text())
        if d:
            self.txt_folder.setText(d)

    def _say(self, text: str, error=False):
        self.lbl_result.setStyleSheet("color: #b3261e;" if error else "")
        self.lbl_result.setText(text)

    def _preview(self):
        """How the text is understood and, with results open, how many objects it finds."""
        try:
            conditions = fo.parse(self.txt_what.text(), self._columns())
        except fo.FindError as exc:
            self.lbl_read.setStyleSheet("color: #b3261e;")
            self.lbl_read.setText(str(exc))
            return
        self.lbl_read.setStyleSheet("color: gray;")
        text = "Finds: " + fo.describe(conditions)
        df = self._shown()
        if self.rb_shown.isChecked() and len(df):
            m = fo.match(df, conditions, *self._options())
            text += f"\n{len(m.rows):,} objects in these results" + fo.notes(m.n_undecided, m.undecided, m.hidden)
        self.lbl_read.setText(text)

    def _options(self) -> tuple:
        """(catalogues an object must be in, galaxy parts too, literature-only entries too)"""
        need = self.datasets() if self.chk_all_sets.isChecked() else ()
        return need, self.chk_parts.isChecked(), self.chk_lit.isChecked()

    # ------------------------------------------------------------ search
    def start(self):
        if self._plan is not None:
            return
        try:
            conditions = fo.parse(self.txt_what.text(), self._columns())
            order = fo.find_field(self.cmb_sort.name(), self._columns())
        except fo.FindError as exc:
            self._say(str(exc), error=True)
            return
        if not self.txt_folder.text().strip():
            self._say("Choose the folder for the CSV file.", error=True)
            return
        plan = {
            "conditions": conditions,
            "sort": order,
            "descending": self.cmb_dir.currentIndex() == 1,
            "datasets": self.datasets(),
            "folder": Path(self.txt_folder.text().strip()).expanduser(),
            "radius": self.sp_radius.value(),
            "what": self.txt_what.text(),
            "finding": fo.Finding(conditions, *self._options()),
            "warnings": [],
            "incomplete": {},  # what a search could not reach -> its targets
        }
        self.save_settings()
        if self.rb_shown.isChecked():
            df = self._shown()
            if not len(df):
                self._say("No results are open: open a results file, or search the sky.", error=True)
                return
            self._plan, self._sources = plan, {}
            self._collect(None, df, self.main.results_path)
            self._finish()
            return
        names = list(dict.fromkeys(t.strip() for t in self.txt_targets.toPlainText().splitlines() if t.strip()))
        if not names:
            self._say("Write at least one target: a name or coordinates.", error=True)
            return
        if self.main.busy():
            self._say("The main window is running a search. Wait for it to end, or cancel it there.", error=True)
            return
        self._plan, self._sources = plan, {}
        self._targets = [(n, *(parse_coordinates(n) or (None, None))) for n in names]
        self._set_running(True)
        self._resolve_next()

    def _set_running(self, on: bool):
        self.btn_find.setEnabled(not on)
        self.btn_cancel.setEnabled(on)
        self.progress.setVisible(on)
        self.progress.setValue(0)
        self.btn_show.setVisible(False)

    def _resolve_next(self):
        """Every name first: a misspelt one is reported before hours of searching, not after."""
        for name, ra, _ in self._targets:
            if ra is None:
                self._say(f"Looking up {name}…")
                self._request += 1
                job = NameResolver(self._request, name)
                job.signals.done.connect(self._resolved)
                job.signals.failed.connect(self._resolve_failed)
                QThreadPool.globalInstance().start(job)
                return
        self._n = 0
        self._run_next()

    def _resolved(self, request, ra, dec, name):
        if request == self._request and self._plan is not None:
            self._targets = [(n, ra, dec) if n == name else (n, r, d) for n, r, d in self._targets]
            self._resolve_next()

    def _resolve_failed(self, request, message):
        if request == self._request and self._plan is not None:
            self._stop(
                f"Could not find the position of {message}\nNothing was searched: correct the name, or write coordinates."
            )

    def _run_next(self):
        if self._plan is None:
            return
        if self._n >= len(self._targets):
            self._finish()
            return
        if self.main.busy():  # started from the main window between two targets
            self._plan["warnings"].append(
                "Stopped before "
                + ", ".join(t[0] for t in self._targets[self._n :])
                + ": the main window started a search."
            )
            self._finish()
            return
        name, ra, dec = self._targets[self._n]
        radius = self._plan["radius"]
        work = self._plan["folder"] / "searches" / f"{fo.file_stem(name)}_r{radius:g}arcmin"
        self._say(self._step())
        self._waiting = True
        self.main.start_search(ra, dec, radius, work)

    def _step(self) -> str:
        n = len(self._targets)
        return f"Searching {self._targets[self._n][0]}" + (f" ({self._n + 1} of {n})" if n > 1 else "") + "…"

    def _run_progress(self, fraction: float, message: str):
        if self._waiting:
            self.progress.setValue(int(1000 * (self._n + fraction) / len(self._targets)))
            self._say(f"{self._step()} {message}")

    def _run_finished(self, path, cancelled: bool):
        if not self._waiting:
            return  # a run of the main window
        self._waiting = False
        name = self._targets[self._n][0]
        if cancelled:
            self._stop("Cancelled. No file was written.")
            return
        if path is None:
            self._plan["warnings"].append(f"The search of {name} failed (see View > Log in the main window).")
        else:
            missing = self.main.lbl_coverage.text().lstrip("⚠ ")
            if missing:
                self._plan["incomplete"].setdefault(missing, []).append(name)
            self._collect(name, self._shown(), path)
        self._n += 1
        QTimer.singleShot(0, self._run_next)  # after the main window has finished with this run

    def cancel(self):
        if self._plan is None:
            return
        self._request += 1  # a name that is still being looked up
        if self._waiting:
            self.main.cancel_run()  # -> _run_finished(None, True)
        else:
            self._stop("Cancelled. No file was written.")

    def _collect(self, target, df: pd.DataFrame, path):
        self._plan["finding"].add(target, df)
        self._sources[target] = path

    def _stop(self, message: str, error=True):
        self._plan, self._targets = None, []
        self._set_running(False)
        self._say(message, error=error)
        self.finished_search.emit(None)

    def _finish(self):
        p = self._plan
        rows = p["finding"].rows()
        warnings = p["warnings"] + [f"{', '.join(names)}: {what}" for what, names in p["incomplete"].items()]
        notes = p["finding"].notes() + "".join(f"\n⚠ {w}" for w in warnings)
        if not len(rows):
            self.model.set_frame(pd.DataFrame())
            self._stop("No object fulfils the conditions; no file was written." + notes, error=False)
            return
        rows = fo.sort(rows, p["sort"], p["descending"])
        fields = [c.field for c in p["conditions"]] + [p["sort"]]
        stem = fo.file_stem(self._targets[0][0] if len(self._targets) == 1 else "", p["what"])
        tab = fo.table(rows, fields, p["datasets"])
        asked = [c for f in fields for c in fo.columns_of(f)]
        self.model.set_frame(rows.assign(**{c: tab[c] for c in asked if c in tab}), ["search_target", *asked])
        self.table.resizeColumnsToContents()
        try:
            path = fo.save(tab, p["folder"], stem)
        except OSError as exc:
            self._stop(f"{len(rows):,} objects found, but the file could not be written:\n{exc}")
            return
        self._plan, self._targets = None, []
        self._set_running(False)
        self.saved = path
        self.btn_show.setVisible(True)
        order = f"{p['sort'].label}, {'high to low' if p['descending'] else 'low to high'}"
        self._say(f"{len(rows):,} objects saved, sorted by {order}:\n{path}{notes}")
        self.main._log(
            f"find objects: {fo.describe(p['conditions'])}; sorted by {order}; {len(rows)} objects -> {path}"
        )
        self.finished_search.emit(path)

    # ------------------------------------------------------------ results
    def _open_folder(self):
        if self.saved is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.saved.parent)))

    def _open_object(self, index):
        row = self.model.frame().iloc[index.row()]
        path = self._sources.get(row.get("search_target"))
        if path is not None:
            self.main.open_bookmark(
                {"source": str(path), "name": row.get("designation"), "object_id": row.get("object_id")}
            )
            self.main.raise_()
            self.main.activateWindow()

    # ------------------------------------------------------------ settings
    def save_settings(self):
        s: QSettings = self.main.settings
        s.setValue("find/what", self.txt_what.text())
        s.setValue("find/targets", self.txt_targets.toPlainText())
        s.setValue("find/radius", self.sp_radius.value())
        s.setValue("find/sky", self.rb_sky.isChecked())
        s.setValue("find/datasets", "|".join(sorted(self._ticked)))
        s.setValue("find/all_datasets", self.chk_all_sets.isChecked())
        s.setValue("find/sort", self.cmb_sort.name())
        s.setValue("find/descending", self.cmb_dir.currentIndex() == 1)
        s.setValue("find/folder", self.txt_folder.text())

    def _restore(self):
        s: QSettings = self.main.settings
        flag = lambda key: str(s.value(key, "false")).lower() == "true"
        self.txt_what.setText(str(s.value("find/what", "")))
        self.txt_targets.setPlainText(str(s.value("find/targets", "")))
        self.sp_radius.setValue(float(s.value("find/radius", 3.0)))
        self._ticked = set(filter(None, str(s.value("find/datasets", "")).split("|")))
        self.chk_all_sets.setChecked(flag("find/all_datasets"))
        self.cmb_sort.set_name(str(s.value("find/sort", "r")))
        self.cmb_dir.setCurrentIndex(int(flag("find/descending")))
        self.txt_folder.setText(str(s.value("find/folder", Path.home() / "finding_objects_runs" / "found")))
        (self.rb_sky if flag("find/sky") or not len(self._shown()) else self.rb_shown).setChecked(True)
