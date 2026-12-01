"""Folder icon with popup grid."""

import logging

from PyQt6.QtCore import QPoint, QRect, QSize, Qt
from PyQt6.QtGui import QIcon, QPainter
from PyQt6.QtWidgets import (
    QGridLayout,
    QLabel,
    QMenu,
    QWidget,
)

from .config import DockConfig
from .desktop_entry import parse_desktop_file

logger = logging.getLogger(__name__)


class FolderIcon(QWidget):
    """Folder icon that opens popup grid of apps."""

    def __init__(self, name: str, children: list[str], config: DockConfig):
        super().__init__()
        self.name = name
        self.children = children
        self.config = config
        self.popup = None
        self.setObjectName("FolderIcon")
        self.setup_ui()

    def setup_ui(self):
        """Load pixmap; transparent hit-test widget."""
        icon = QIcon.fromTheme("folder")
        self._pixmap = icon.pixmap(QSize(self.config.icon_size, self.config.icon_size))
        self.setToolTip(self.name)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFixedSize(self.config.icon_size, self.config.icon_size)
        logger.debug(f"FolderIcon created for {self.name}")

    def mouseReleaseEvent(self, event):
        """Handle clicks."""
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_popup()
        elif event.button() == Qt.MouseButton.RightButton:
            from .layer_shell import layer_shell_active
            if layer_shell_active():
                from .context_menu import _SEP, _show_overlay_menu
                items = [
                    ("Open Folder", self.show_popup, True),
                    ("Add App to Folder...", lambda: logger.info("TODO: Add app to folder"), True),
                    ("Remove Folder", lambda: logger.info("TODO: Remove folder"), True),
                ]
                dock_window = self.window()
                anchor = dock_window.local_to_screen(self.mapTo(dock_window, self.rect().center()))
                _show_overlay_menu(items, anchor, self, dock_window=dock_window)
                logger.info("overlay popup: folder context menu")
            else:
                logger.info("native popup: folder context menu")
                menu = QMenu(self)
                menu.addAction(QIcon.fromTheme("folder-open"), "Open Folder", self.show_popup)
                menu.addAction(
                    QIcon.fromTheme("list-add"),
                    "Add App to Folder...",
                    lambda: logger.info("TODO: Add app to folder"),
                )
                menu.addAction(
                    QIcon.fromTheme("list-remove"),
                    "Remove Folder",
                    lambda: logger.info("TODO: Remove folder"),
                )
                menu.exec(event.globalPosition().toPoint())
        else:
            super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        """No-op: DockBar paints us."""
        pass

    def toggle_popup(self):
        """Toggle folder popup visibility."""
        if self.popup and self.popup.isVisible():
            self.popup.close()
            self.popup = None
        else:
            self.show_popup()

    def show_popup(self):
        """Show folder popup with app grid."""
        apps = []
        for desktop_path in self.children:
            app_entry = parse_desktop_file(desktop_path)
            if app_entry:
                apps.append(app_entry)

        if not apps:
            logger.warning(f"Folder '{self.name}' has no valid apps")
            return

        content = FolderPopup(self, apps, self.config)

        from .layer_shell import layer_shell_active
        if layer_shell_active():
            from .overlay_popup import OverlayPopup
            dock_window = self.window()
            anchor = dock_window.local_to_screen(self.mapTo(dock_window, self.rect().center()))
            screen = self.screen()
            self.popup = OverlayPopup(content, anchor, screen, placement="above",
                                      dock_window=dock_window)
            self.popup.closed.connect(lambda: setattr(self, "popup", None))
            logger.info(f"overlay popup: folder '{self.name}' with {len(apps)} apps")
        else:
            self.popup = content
            icon_global_pos = self.mapToGlobal(QPoint(0, 0))
            popup_x = icon_global_pos.x()
            popup_y = icon_global_pos.y() - content.height() - 10
            screen_geo = self.screen().geometry()
            if popup_y < screen_geo.top():
                popup_y = icon_global_pos.y() + self.height() + 10
            content.move(popup_x, popup_y)
            content.show()
            logger.info(f"native popup: folder '{self.name}' with {len(apps)} apps")

    def close_popup(self):
        """Close folder popup."""
        if self.popup:
            self.popup.close()
            self.popup = None


class FolderPopup(QWidget):
    """Popup window showing folder contents in grid."""

    def __init__(self, parent, apps: list, config: DockConfig):
        super().__init__(None, Qt.WindowType.FramelessWindowHint)
        self.parent_folder = parent
        self.apps = apps
        self.config = config
        self.setObjectName("FolderPopup")
        self.setup_ui()

    def setup_ui(self):
        """Create popup grid UI."""
        layout = QGridLayout(self)
        layout.setSpacing(8)
        layout.setContentsMargins(12, 12, 12, 12)

        if not self.apps:
            # Empty folder
            label = QLabel("No apps in folder")
            label.setStyleSheet("color: rgba(255, 255, 255, 150);")
            layout.addWidget(label, 0, 0)
        else:
            # Add app icons in grid (4 columns)
            from .app_icon import AppIcon

            for i, app in enumerate(self.apps):
                icon = AppIcon(app, self.config)
                # Connect click to close popup after launch
                icon.mouseReleaseEvent  # AppIcon handles launch on click
                row = i // 4
                col = i % 4
                layout.addWidget(icon, row, col)

        # Style
        self.setStyleSheet("""
            QWidget#FolderPopup {
                background-color: rgba(30, 30, 46, 240);
                border-radius: 12px;
                border: 1px solid rgba(255, 255, 255, 50);
            }
        """)

        self.adjustSize()

    def close_after_launch(self):
        """Close popup after app is launched."""
        self.parent_folder.close_popup()

    def focusOutEvent(self, event):
        """Close when focus lost."""
        self.close()
        super().focusOutEvent(event)
