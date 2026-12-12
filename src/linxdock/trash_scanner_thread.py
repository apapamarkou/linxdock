"""Async trash scanner thread for the trash dock icon."""

import logging
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal

logger = logging.getLogger(__name__)



class TrashScannerThread(QThread):
    """Scan the trash directory off the main thread.

    Signals:
        scan_complete (bool): emitted with ``True`` when the trash is empty,
            ``False`` when it contains at least one item.
    """

    scan_complete: pyqtSignal = pyqtSignal(bool)

    def __init__(self, trash_path: Path | None = None):
        super().__init__()
        # None = scan every trash dir (home + per-volume); a path is for tests.
        self._trash_path = trash_path

    def run(self) -> None:
        """Scan the trash directory and emit scan_complete with the result."""
        is_empty = self._scan()
        self.scan_complete.emit(is_empty)

    def _scan(self) -> bool:
        """Return ``True`` if the trash directory is empty (or absent)."""
        if self._trash_path is None:
            from .trash_dirs import trash_is_empty

            return trash_is_empty()
        logger.debug("TrashScannerThread._scan: scanning %s", self._trash_path)
        try:
            if not self._trash_path.exists():
                return True
            return not any(self._trash_path.iterdir())
        except OSError:
            logger.warning(
                "TrashScannerThread._scan: OSError reading %s", self._trash_path
            )
            return True
