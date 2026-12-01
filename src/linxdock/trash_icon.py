"""Trash icon with drag-accept."""

import logging
import subprocess
from pathlib import Path

from PyQt6.QtCore import QFileSystemWatcher, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from .config import DockConfig

logger = logging.getLogger(__name__)


class TrashIcon(QWidget):
    """Trash icon (always at dock end)."""

    files_trashed = pyqtSignal(list)

    def __init__(self, config: DockConfig):
        super().__init__()
        self.config = config
        self.setObjectName("TrashIcon")
        self.drag_hover = False
        self.setup_ui()
        self.setup_trash_watcher()

    def setup_ui(self):
        """Load pixmap; transparent hit-test widget."""
        from PyQt6.QtCore import QSize
        self.setAcceptDrops(True)
        self.setToolTip("Trash")
        self.update_icon()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFixedSize(self.config.icon_size, self.config.icon_size)
        logger.debug("TrashIcon created")

    def update_icon(self):
        """Update pixmap based on trash state."""
        from PyQt6.QtCore import QSize
        trash_path = Path.home() / ".local/share/Trash/files"
        is_empty = not any(trash_path.iterdir()) if trash_path.exists() else True
        icon_name = "user-trash" if is_empty else "user-trash-full"
        icon = QIcon.fromTheme(icon_name)
        self._pixmap = icon.pixmap(QSize(self.config.icon_size, self.config.icon_size))
        self.update()
        logger.debug(f"Trash icon updated: {icon_name}")

    def open_trash(self):
        """Open file manager to trash location."""
        from PyQt6.QtGui import QDesktopServices
        from PyQt6.QtCore import QUrl
        success = QDesktopServices.openUrl(QUrl("trash:///"))
        if not success:
            trash_path = Path.home() / ".local/share/Trash/files"
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(trash_path)))
        logger.info("Opened trash in file manager")

    def dragEnterEvent(self, event):
        """Accept file drops and app reorder drops."""
        mime = event.mimeData()
        if mime.hasUrls() or mime.hasFormat("application/x-linxdock-reorder"):
            event.acceptProposedAction()
            self.drag_hover = True
            self.update()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        """Continue accepting drag."""
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        """Clear hover state."""
        self.drag_hover = False
        self.update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        """Handle file/app drop."""
        mime = event.mimeData()

        if mime.hasUrls():
            # Move files to trash
            paths = [url.toLocalFile() for url in mime.urls()]
            self.move_files_to_trash(paths)
            event.acceptProposedAction()

        elif mime.hasFormat("application/x-linxdock-reorder"):
            # Unpin app
            desktop_path = bytes(mime.data("application/x-linxdock-reorder")).decode(
                "utf-8"
            )
            self.unpin_app(desktop_path)
            event.acceptProposedAction()

        else:
            event.ignore()

        self.drag_hover = False
        self.update()

    def move_files_to_trash(self, paths: list[str]):
        """Move files to trash using GIO.

        Args:
            paths: List of file paths to trash
        """
        trashed = []
        for path in paths:
            try:
                # Use gio trash command (most reliable)
                result = subprocess.run(
                    ["gio", "trash", path],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    check=False,
                )

                if result.returncode == 0:
                    logger.info(f"Moved to trash: {path}")
                    trashed.append(path)
                else:
                    logger.error(f"Failed to trash {path}: {result.stderr}")

            except subprocess.TimeoutExpired:
                logger.error(f"Timeout trashing {path}")
            except FileNotFoundError:
                logger.error("'gio' command not found")
                break

        if trashed:
            self.files_trashed.emit(trashed)

    def unpin_app(self, desktop_path: str):
        """Unpin app from dock.

        Args:
            desktop_path: .desktop file path
        """
        # Get parent DockBar
        if self.parent() and hasattr(self.parent(), "unpin_app"):
            self.parent().unpin_app(desktop_path)
            logger.info(f"Unpinned app via trash drop: {desktop_path}")

    def setup_trash_watcher(self):
        """Watch trash directory for changes."""
        self.trash_watcher = QFileSystemWatcher()
        trash_path = Path.home() / ".local/share/Trash/files"
        trash_path.mkdir(parents=True, exist_ok=True)
        self.trash_watcher.addPath(str(trash_path))
        self.trash_watcher.directoryChanged.connect(lambda: self.update_icon())

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.open_trash()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        """No-op: DockBar paints us. Draw hover ring only."""
        if self.drag_hover:
            from PyQt6.QtCore import QRect
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor(243, 139, 168, 160), 3))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            s = self.config.icon_size
            r = s // 2 + 4
            painter.drawEllipse(s // 2 - r, s // 2 - r, r * 2, r * 2)
