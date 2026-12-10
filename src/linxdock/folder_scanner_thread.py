"""Async folder scanner thread for home-folder dock icons."""

import logging

from PyQt6.QtCore import QThread, pyqtSignal

from .folder_scanner import _GRID_MAX_COLS, _GRID_MAX_ROWS, _recent_files

logger = logging.getLogger(__name__)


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
        return _recent_files(self._folder_path, self._n)
