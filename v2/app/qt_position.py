"""Positions typed by the user: coordinates, or an object name resolved with CDS Sesame off the GUI thread (moved out of
qt_app.py in 2.73.0, unchanged, for the main window and the Find objects window)."""

from __future__ import annotations

from PySide6.QtCore import QObject, QRunnable, Signal

from positions import parse_coordinates, resolve  # noqa: F401  (parse_coordinates: for the windows)


class NameResolver(QRunnable):
    """Resolve an object name to ICRS coordinates (CDS Sesame) off the GUI thread."""

    class Signals(QObject):
        done = Signal(int, float, float, str)
        failed = Signal(int, str)

    def __init__(self, request: int, name: str):
        super().__init__()
        self.request = request
        self.name = name
        self.signals = self.Signals()

    def run(self):
        try:
            self.signals.done.emit(self.request, *resolve(self.name), self.name)
        except Exception as exc:  # network / unknown name
            self.signals.failed.emit(self.request, f"{self.name}: {exc}")
