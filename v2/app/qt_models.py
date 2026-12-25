"""Qt models for the Finding Objects desktop app: a pandas-backed table model
and a sort/filter proxy (class, status and free-text filters)."""

from __future__ import annotations
import math
import pandas as pd
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt
from PySide6.QtGui import QColor
from qt_icons import GAL_AGN

CLASS_COLORS = {"STAR": "#d9822b", "GALAXY": "#2b6cb0", "QSO": "#7b3fb5", "UNKNOWN": "#8a8f98"}
TABLE_COLUMNS = [
    "designation",
    "primary_class",
    "primary_provenance",
    "secondary_class",
    "subclass",
    "subclass_provenance",
    "subclass_tags",
    "primary_confidence",
    "classification_status",
    "p_star",
    "p_galaxy",
    "p_qso",
    "separation_arcmin",
    "n_components",
    "ra",
    "dec",
    "designation_catalog",
    "catalogs",
]
HEADERS = {
    "designation": "Name",
    "subclass": "Sub-class",
    "subclass_tags": "Attributes",
    "n_components": "Parts",
    "designation_catalog": "Name from",
    "separation_arcmin": "Dist (′)",
    "primary_class": "Class",
    "secondary_class": "Also",
    # 2.51.0: CATALOG (copied from a catalogue), EXTERNAL_CLASSIFIER (another
    # survey's classifier) or INFERRED (our inference from measurements)
    "primary_provenance": "Class from",
    "subclass_provenance": "Sub-class from",
    # 2.52.0: the label's probability under the sky prior (= its p_*; calibrated on
    # held-out COSMOS and set-B fields, ALGORITHM.md section 5)
    "primary_confidence": "P(class)",
    "classification_status": "Status",
    "p_star": "P(star)",
    "p_galaxy": "P(galaxy)",
    "p_qso": "P(QSO)",
    "ra": "RA",
    "dec": "Dec",
    "catalogs": "Catalogs",
    # shown in the Find objects list only (qt_finder.py, 2.73.0)
    "search_target": "Target",
    "std_z_spec": "Redshift",
}


# NED and SIMBAD compile the literature; an entry seen only there has no
# detection in the collected surveys (v2/summary.py, 2.54.0).
LITERATURE = frozenset({"NED", "SIMBAD"})


def literature_only(df: pd.DataFrame) -> pd.Series:
    """Rows whose catalogues are all literature compilations (NED / SIMBAD)."""
    if "catalogs" not in df:
        return pd.Series(False, index=df.index)
    cats = df["catalogs"].fillna("").astype(str).map(lambda s: frozenset(c for c in s.split("|") if c))
    return cats.map(lambda c: bool(c) and c <= LITERATURE).astype(bool)


# What the "Also" column means, by secondary_class_reason (2.58.0 review).  The two 2.46.0 dual readings
# are the same object read under the other catalogue convention; the faint quasar candidate is a lead, not
# a class: shown as "QSO?" in grey so it does not read like the dual labels.
# The X-ray reading (2.71.0, V2_AGN_HOST=xray, off by default) is stored as QSO like the others, but 57 of its
# 70 checked objects are below quasar luminosity: shown (2.72.0) as "X-ray AGN" in the colour of the AGN-host glyph.
# Numbers: benchmark/cosmos_xray_agn/results_2026-12-25_xray_mark/metrics.json (test_app.py compares them).
SECONDARY_NOTES = {
    "QSO_RESOLVED_HOST": "Quasar with a resolved host galaxy (Legacy Surveys model): also a galaxy.",
    "GALAXY_WISE_AGN": "Galaxy with WISE AGN colours (Stern 2012 / Assef 2018): also a quasar / AGN.",
    "FAINT_QSO_CANDIDATE": (
        "Faint quasar candidate, not a classification: 22 <= LS r < 24 and P(QSO) at or above the candidate\n"
        "threshold (0.1 by default; V2_FAINT_QSO_CANDIDATE changes it).\n"
        "Measured at the default 0.1 in the 21 deep COSMOS fields not used to choose it: about 1 in 4 such\n"
        "candidates was a type-1 quasar (29 of 119 = 24 %, 95 % interval 18-33 %; counted where HST/ACS covers\n"
        "the field), and 48 % (39-58 %) of the type-1 quasars at 22 <= r < 24 were labelled QSO or flagged.\n"
        "The truth is X-ray selected, so the purity is a lower bound; a lower threshold gives fewer.\n"
        "Needs a spectrum or X-ray / variability data to confirm."
    ),
    "GALAXY_XRAY_AGN": (
        "Galaxy with an active nucleus (AGN) seen in X-rays; the class stays GALAXY and it is usually not a quasar.\n"
        "Rule: Legacy Surveys r < 22 and log(fX/fopt) >= -1 (ratio of Maccacaro et al. 1988, AGN limit of\n"
        "Xue et al. 2010; the value of this object is in its evidence list, rule XRAY-001).\n"
        "Measured in 17 deep COSMOS fields: of 70 such galaxies with a known X-ray luminosity, 63 (90 %, 95 %\n"
        "interval 81-95 %) reach that of an AGN (3e42 erg/s) and 13 that of a quasar (1e44 erg/s).\n"
        "Not measured where the X-ray data are shallow. A spectrum is needed to confirm."
    ),
}
CANDIDATE_TEXT = {"FAINT_QSO_CANDIDATE": "QSO?"}
# What the "Also" column shows instead of the stored class, by reason.
SECONDARY_TEXT = {**CANDIDATE_TEXT, "GALAXY_XRAY_AGN": "X-ray AGN"}


def class_color(name: str) -> QColor:
    return QColor(CLASS_COLORS.get(str(name), CLASS_COLORS["UNKNOWN"]))


class DataFrameModel(QAbstractTableModel):
    """Read-only view of selected columns of a results DataFrame (rows keep
    their DataFrame position so other widgets can refer to them)."""

    def __init__(self, df: pd.DataFrame | None = None, parent=None):
        super().__init__(parent)
        self._df = pd.DataFrame()
        self._cols: list[str] = []
        self._icons: list | None = None
        self._kinds: list[dict] | None = None
        self._sort_keys: dict[str, object] = {}
        if df is not None:
            self.set_frame(df)

    def set_frame(self, df: pd.DataFrame, extra=()) -> None:
        """Show ``df``; ``extra``: columns to show after the class (the values a search asked for, qt_finder.py)."""
        self.beginResetModel()
        self._df = df.reset_index(drop=True)
        self._icons = None
        self._kinds = None
        self._sort_keys = {}
        cols = [c for c in TABLE_COLUMNS if c in self._df.columns]
        if "designation" not in cols and "object_id" in self._df.columns:  # very old results only
            cols.insert(0, "object_id")
        extra = [c for c in dict.fromkeys(extra) if c in self._df.columns and c not in cols]
        at = cols.index("primary_class") + 1 if "primary_class" in cols else len(cols)
        cols[at:at] = extra
        self._cols = cols
        self.endResetModel()

    def frame(self) -> pd.DataFrame:
        return self._df

    # Columns kind_of() reads: converting only these (not the several hundred
    # result columns) to records, once per result set, for the table icons
    # and the sky map alike (2.19.1: done twice, on the whole frame).
    KIND_COLUMNS = ("primary_class", "subclass_code", "subclass_tags", "n_components")

    def kinds(self) -> list[dict]:
        if self._kinds is None:
            from qt_icons import kind_of

            cols = [c for c in self.KIND_COLUMNS if c in self._df.columns]
            self._kinds = (
                [kind_of(r) for r in self._df[cols].to_dict("records")]
                if cols
                else [kind_of({}) for _ in range(len(self._df))]
            )
        return self._kinds

    def sort_keys(self, col: int):
        """Per-column sort keys as one array (numeric: NaN lowest; else text),
        so sorting compares array items instead of calling data() twice per
        comparison (2.19.1)."""
        import numpy as np

        name = self._cols[col]
        keys = self._sort_keys.get(name)
        if keys is None:
            s = self._df[name]
            if name == "secondary_class" and "secondary_class_reason" in self._df:  # sorted as shown
                s = self._df["secondary_class_reason"].map(SECONDARY_TEXT).fillna(s)
            num = pd.to_numeric(s, errors="coerce")
            if s.notna().any() and num.notna().sum() == s.notna().sum():
                keys = num.fillna(-np.inf).to_numpy(float)
            else:
                keys = s.fillna("").astype(str).to_numpy(dtype=object)
            self._sort_keys[name] = keys
        return keys

    def _icon(self, row: int):
        if self._icons is None:
            from qt_icons import icon

            cache, icons = {}, []
            for k in self.kinds():
                key = repr(sorted(k.items()))
                if key not in cache:
                    cache[key] = icon(k, 16)
                icons.append(cache[key])
            self._icons = icons
        return self._icons[row] if row < len(self._icons) else None

    def _reason_at(self, row: int) -> str:
        if "secondary_class_reason" not in self._df:
            return ""
        v = self._df.iat[row, self._df.columns.get_loc("secondary_class_reason")]
        return "" if v is None or (isinstance(v, float) and v != v) else str(v)

    def _status_at(self, row: int) -> str:
        if "classification_status" not in self._df:
            return ""
        return str(self._df.iat[row, self._df.columns.get_loc("classification_status")])

    def column_name(self, col: int) -> str:
        return self._cols[col]

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._df)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._cols)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role != Qt.DisplayRole:
            return None
        if orientation == Qt.Horizontal:
            return HEADERS.get(self._cols[section], self._cols[section])
        return str(section + 1)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        col = self._cols[index.column()]
        value = self._df.iat[index.row(), self._df.columns.get_loc(col)]
        if hasattr(value, "item"):  # numpy scalar -> Python (Qt cannot take numpy types)
            value = value.item()
        reason = self._reason_at(index.row()) if col == "secondary_class" else ""
        if role == Qt.DisplayRole:
            if reason in SECONDARY_TEXT and value:
                return SECONDARY_TEXT[reason]
            if isinstance(value, float):
                if math.isnan(value):
                    # a NED / SIMBAD type without a measurement has no probability (2.54.0)
                    if col == "primary_confidence" and self._status_at(index.row()) == "LITERATURE_LABEL":
                        return "literature"
                    return ""
                return f"{value:.5f}" if col in ("ra", "dec") else f"{value:.3f}"
            return "" if value is None else str(value)
        if role == Qt.ForegroundRole and reason == "GALAXY_XRAY_AGN":
            return QColor(GAL_AGN)
        if role == Qt.ForegroundRole and col in ("primary_class", "secondary_class"):
            return class_color("UNKNOWN" if reason in CANDIDATE_TEXT else value)
        if role == Qt.ToolTipRole and col == "secondary_class" and reason in SECONDARY_NOTES:
            note = SECONDARY_NOTES[reason]
            if reason in CANDIDATE_TEXT and "p_qso" in self._df:  # the object's own probability (PR #74 review)
                p = pd.to_numeric(
                    pd.Series([self._df.iat[index.row(), self._df.columns.get_loc("p_qso")]]), errors="coerce"
                )[0]
                if p == p:
                    note = f"P(QSO) of this object: {p:.2f}.\n" + note
            return note
        if role == Qt.DecorationRole and index.column() == 0:
            return self._icon(index.row())
        if role == Qt.ToolTipRole and col in ("subclass", "designation"):
            basis = (
                self._df.iat[index.row(), self._df.columns.get_loc("subclass_basis")]
                if "subclass_basis" in self._df
                else None
            )
            return None if basis is None or (isinstance(basis, float) and basis != basis) else str(basis)
        if role == Qt.TextAlignmentRole and isinstance(value, float):
            return int(Qt.AlignRight | Qt.AlignVCenter)
        return None


class ResultsFilter(QSortFilterProxyModel):
    """Filters rows by class, status and a case-insensitive text match on the
    catalogue designations and catalogue list."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cls = "ALL"
        self._status = "ALL"
        self._text = ""
        self._components = False
        self._literature = False
        self._high_only = False
        self._a_high = None
        self._a_cls = self._a_status = self._a_text = self._a_part = self._a_lit = None
        self._n_cached = -1

    def _refilter(self, apply):
        # Qt >= 6.10 replaces invalidateFilter() with begin/endFilterChange().
        if hasattr(self, "beginFilterChange"):
            self.beginFilterChange()
            apply()
            self.endFilterChange()
        else:
            apply()
            self.invalidateFilter()

    # Each setter refilters only when its value changes (typing in the
    # search box called all four on every keystroke).
    def _set(self, name, value):
        if getattr(self, name) != value:
            self._refilter(lambda: setattr(self, name, value))

    def set_class(self, cls: str):
        self._set("_cls", cls)

    def set_status(self, status: str):
        self._set("_status", status)

    def set_text(self, text: str):
        self._set("_text", text.strip().lower())

    def set_show_components(self, on: bool):
        """Show the parts of large galaxies (hidden by default: they are listed under their host)."""
        self._set("_components", bool(on))

    def set_show_literature(self, on: bool):
        """Show entries known only from NED / SIMBAD (hidden by default, 2.54.0)."""
        self._set("_literature", bool(on))

    def set_high_only(self, on: bool):
        """Only high-confidence objects (2.36.0)."""
        self._set("_high_only", bool(on))

    def setSourceModel(self, model):
        # Connected before the proxy's own reset handler, so the column arrays
        # match the new frame when the proxy refilters it.
        model.modelReset.connect(self._cache)
        super().setSourceModel(model)
        self._cache()

    def _cache(self):
        # Column arrays once per result set: filtering thousands of rows must
        # not go through per-row pandas indexing.
        df = self.sourceModel().frame()
        self._n_cached = len(df)
        # fillna first: with pandas' string dtype astype(str) keeps missing values as NaN
        col = lambda c: df[c].fillna("").astype(str).to_numpy(dtype=object) if c in df else None
        self._a_cls, self._a_status = col("primary_class"), col("classification_status")
        self._a_part = df["parent_object_id"].notna().to_numpy() if "parent_object_id" in df else None
        self._a_lit = literature_only(df).to_numpy() if "catalogs" in df else None
        self._a_high = df["high_confidence"].fillna(False).astype(bool).to_numpy() if "high_confidence" in df else None
        parts = [
            a
            for a in (
                col("designation"),
                col("subclass"),
                col("subclass_tags"),
                col("catalog_designations"),
                col("catalogs"),
                col("object_id"),
            )
            if a is not None
        ]
        self._a_text = [" ".join(t).lower() for t in zip(*parts)] if parts else None

    def filterAcceptsRow(self, row, parent):
        if self._n_cached != self.sourceModel().rowCount():  # never index arrays of an older frame
            self._cache()
        if not self._components and self._a_part is not None and self._a_part[row]:
            return False
        # a galaxy part follows "Show galaxy parts" whatever its catalogues
        if (
            not self._literature
            and self._a_lit is not None
            and self._a_lit[row]
            and not (self._a_part is not None and self._a_part[row])
        ):
            return False
        if self._high_only and (self._a_high is None or not self._a_high[row]):
            return False
        if self._cls != "ALL" and self._a_cls is not None and self._a_cls[row] != self._cls:
            return False
        if self._status != "ALL" and self._a_status is not None and self._a_status[row] != self._status:
            return False
        if self._text and self._a_text is not None and self._text not in self._a_text[row]:
            return False
        return True

    def lessThan(self, left, right):
        # The source is always a DataFrameModel and Qt sorts one column at a
        # time: compare its precomputed per-column keys.
        keys = self.sourceModel().sort_keys(left.column())
        return bool(keys[left.row()] < keys[right.row()])
