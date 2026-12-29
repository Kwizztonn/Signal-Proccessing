"""Log file of the program, and a message on the screen for errors that no code has caught.

The hook that pyqtgraph installs only prints such an error, and the Windows program has no console to print to.
"""
from __future__ import annotations

import faulthandler
import logging
import logging.handlers
import sys
import traceback
from pathlib import Path

from PyQt6.QtCore import QObject, QStandardPaths, Qt, pyqtSignal
from PyQt6.QtWidgets import QApplication, QMessageBox

__all__ = ["LOG", "ErrorReporter", "default_log_path", "start_log"]

LOG = logging.getLogger("trdsp")
MAX_LOG_BYTES = 1_000_000  # one older file of the same size is kept


def default_log_path() -> Path:
    """%LOCALAPPDATA%/TRDSP/trdsp.log on Windows, the user data folder elsewhere."""
    folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
    return Path(folder) / "TRDSP" / "trdsp.log"


def start_log(path: Path) -> bool:
    """Write LOG to `path` and the Python stack of a hard crash beside it; False if the folder cannot be written."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(path, maxBytes=MAX_LOG_BYTES, backupCount=1, encoding="utf-8")
        crash_file = open(path.with_name("trdsp_crash.log"), "a", encoding="utf-8")  # must stay open until the end
    except OSError:
        return False
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    LOG.addHandler(handler)
    LOG.setLevel(logging.INFO)
    faulthandler.enable(crash_file)
    return True


class ErrorReporter(QObject):
    """Create it in the interface thread and set `sys.excepthook = reporter.report`; errors may come from any thread."""

    _happened = pyqtSignal(str)

    def __init__(self, log_path: Path | None) -> None:
        super().__init__()
        self._where = f"Details: {log_path}" if log_path else "No log file could be written."
        self._shown: set[str] = set()
        # Queued: the box opens in the interface thread, and not in the middle of the painting that failed.
        self._happened.connect(self._show, Qt.ConnectionType.QueuedConnection)

    def report(self, kind, error, trace) -> None:
        """Log every error; a kind of error repeated at the same line, as in a mouse move, gets one box."""
        if issubclass(kind, KeyboardInterrupt):
            sys.__excepthook__(kind, error, trace)
            return
        LOG.error("Uncaught error", exc_info=(kind, error, trace))
        last = traceback.extract_tb(trace)[-1:]
        place = f" ({Path(last[0].filename).name}, line {last[0].lineno})" if last else ""
        if (key := f"{kind.__name__}{place}") not in self._shown:
            self._shown.add(key)
            self._happened.emit(f"{kind.__name__}: {error}{place}")

    def _show(self, text: str) -> None:
        QMessageBox.critical(QApplication.activeWindow(), "Internal error",
                             f"An internal error happened. The last action may be incomplete.\n\n{text}\n\n{self._where}")
