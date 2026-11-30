"""Trash icon with drag-accept."""

import logging
import subprocess
from pathlib import Path

from PyQt6.QtCore import QFileSystemWatcher, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QDesktopServices, QIcon, QPainter, QPen
from PyQt6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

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
        """Create trash icon UI."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        # Icon button
        self.icon_button = QPushButton()
        self.icon_button.setObjectName("IconButton")
        self.icon_button.setFlat(True)
        self.icon_button.setFixedSize(self.config.icon_size, self.config.icon_size)

        # Trash icon (will update based on empty/full)
        self.update_icon()

        # Connect click
        self.icon_button.clicked.connect(self.open_trash)

        # Tooltip
        self.icon_button.setToolTip("Trash")

        # Accept drops
        self.setAcceptDrops(True)

        layout.addWidget(self.icon_button)

        # Trash label (optional)
        if self.config.show_labels:
            self.trash_label = QLabel("Trash")
            self.trash_label.setObjectName("TrashLabel")
            self.trash_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.trash_label.setStyleSheet(
                f"color: white; font-size: {self.config.label_font_size}px;"
            )
            layout.addWidget(self.trash_label)

        logger.debug("TrashIcon created")

    def setup_trash_watcher(self):
        """Watch trash directory for changes."""
        self.trash_watcher = QFileSystemWatcher()
        trash_path = Path.home() / ".local/share/Trash/files"
        trash_path.mkdir(parents=True, exist_ok=True)

        self.trash_watcher.addPath(str(trash_path))
        self.trash_watcher.directoryChanged.connect(lambda: self.update_icon())

        logger.debug(f"Watching trash directory: {trash_path}")

    def update_icon(self):
        """Update icon based on trash state (empty/full)."""
        trash_path = Path.home() / ".local/share/Trash/files"
        is_empty = not any(trash_path.iterdir()) if trash_path.exists() else True

        icon_name = "user-trash" if is_empty else "user-trash-full"
        icon = QIcon.fromTheme(icon_name)
        self.icon_button.setIcon(icon)

        logger.debug(f"Trash icon updated: {icon_name}")

    def open_trash(self):
        """Open file manager to trash location."""
        success = QDesktopServices.openUrl(QUrl("trash:///"))
        if not success:
            # Fallback to file path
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

    def paintEvent(self, event):
        """Draw drag hover indicator."""
        super().paintEvent(event)

        if self.drag_hover:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)

            # Draw glow ring
            painter.setPen(QPen(QColor(243, 139, 168, 120), 3))
            painter.setBrush(Qt.BrushStyle.NoBrush)

            # Draw ellipse around icon button
            icon_rect = self.icon_button.geometry()
            center_x = icon_rect.center().x()
            center_y = icon_rect.center().y()
            radius = icon_rect.width() // 2 + 4

            painter.drawEllipse(
                center_x - radius, center_y - radius, radius * 2, radius * 2
            )
