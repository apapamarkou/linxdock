"""Async folder scanner thread for home-folder dock icons."""

import logging
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal

logger = logging.getLogger(__name__)

_GRID_MAX_COLS = 5
_GRID_MAX_ROWS = 5


class FolderScannerThread(QThread):
    """Scan a folder for recent files off the main thread.

    Signals:
        scan_complete (list[Path]): emitted with the sorted file list when done.
    """

    scan_complete: pyqtSignal = pyqtSignal(list)

    def __init__(self, folder_path: str, n: int = _GRID_MAX_COLS * _GRID_MAX_ROWS):
        super().__init__()
        self._folder_path = folder_path
        self._n = n

    def run(self) -> None:
        """Scan the folder and emit scan_complete with the results."""
        files = self._scan()
        self.scan_complete.emit(files)

    def _scan(self) -> list:
        """Return up to *self._n* regular files from *self._folder_path*, newest first."""
        logger.debug("FolderScannerThread._scan: scanning %s", self._folder_path)
        try:
            p = Path(self._folder_path)
            if not p.is_dir():
                return []
            entries = []
            for child in p.iterdir():
                if child.name.startswith("."):
                    continue  # skip hidden files
                if child.is_file():
                    try:
                        entries.append((child.stat().st_mtime, child))
                    except OSError:
                        pass
            entries.sort(reverse=True)  # newest first
            return [child for _, child in entries[: self._n]]
        except OSError:
            return []
