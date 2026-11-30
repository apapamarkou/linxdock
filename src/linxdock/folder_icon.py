"""Folder icon with popup grid."""

import logging

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QGridLayout,
    QLabel,
    QMenu,
    QPushButton,
    QVBoxLayout,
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
        """Create folder icon UI."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        # Icon button
        self.icon_button = QPushButton()
        self.icon_button.setObjectName("IconButton")
        self.icon_button.setFlat(True)
        self.icon_button.setFixedSize(self.config.icon_size, self.config.icon_size)

        # Folder icon
        icon = QIcon.fromTheme("folder")
        self.icon_button.setIcon(icon)
        self.icon_button.setIconSize(self.icon_button.size())

        # Connect click
        self.icon_button.clicked.connect(self.toggle_popup)

        # Tooltip
        self.icon_button.setToolTip(self.name)

        layout.addWidget(self.icon_button)

        # Folder label (optional)
        if self.config.show_labels:
            self.folder_label = QLabel(self.name[:10])
            self.folder_label.setObjectName("FolderLabel")
            self.folder_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.folder_label.setStyleSheet(
                f"color: white; font-size: {self.config.label_font_size}px;"
            )
            layout.addWidget(self.folder_label)

        logger.debug(f"FolderIcon created for {self.name}")

    def toggle_popup(self):
        """Toggle folder popup visibility."""
        if self.popup and self.popup.isVisible():
            self.popup.close()
            self.popup = None
        else:
            self.show_popup()

    def show_popup(self):
        """Show folder popup with app grid."""
        # Parse all children .desktop files
        apps = []
        for desktop_path in self.children:
            app_entry = parse_desktop_file(desktop_path)
            if app_entry:
                apps.append(app_entry)

        if not apps:
            logger.warning(f"Folder '{self.name}' has no valid apps")
            return

        # Create popup
        self.popup = FolderPopup(self, apps, self.config)

        # Position popup above icon
        icon_global_pos = self.mapToGlobal(QPoint(0, 0))
        popup_x = icon_global_pos.x()
        popup_y = icon_global_pos.y() - self.popup.height() - 10

        # Adjust if off-screen
        screen = self.screen().geometry()
        if popup_y < screen.top():
            popup_y = icon_global_pos.y() + self.height() + 10

        self.popup.move(popup_x, popup_y)
        self.popup.show()
        logger.info(f"Opened folder popup for '{self.name}' with {len(apps)} apps")

    def close_popup(self):
        """Close folder popup."""
        if self.popup:
            self.popup.close()
            self.popup = None

    def mouseReleaseEvent(self, event):
        """Handle right-click for context menu."""
        if event.button() == Qt.MouseButton.RightButton:
            menu = QMenu(self)
            menu.addAction(
                QIcon.fromTheme("folder-open"), "Open Folder", self.show_popup
            )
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


class FolderPopup(QWidget):
    """Popup window showing folder contents in grid."""

    def __init__(self, parent, apps: list, config: DockConfig):
        super().__init__(parent.window(), Qt.WindowType.Popup)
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
                icon.icon_button.clicked.connect(self.close_after_launch)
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
