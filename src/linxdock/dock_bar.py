"""Dock bar widget with app icons."""

import logging

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QBrush, QColor, QPainter, QPen
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QWidget

from .app_icon import AppIcon
from .config import DockConfig
from .context_menu import create_dock_context_menu
from .desktop_entry import parse_desktop_file


class SeparatorWidget(QFrame):
    """Thin vertical line separator."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Separator")
        self.setFrameShape(QFrame.Shape.VLine)
        self.setFrameShadow(QFrame.Shadow.Sunken)
        self.setStyleSheet("background-color: rgba(255, 255, 255, 50); max-width: 1px;")
        self.setFixedWidth(1)

logger = logging.getLogger(__name__)


class DockBar(QWidget):
    """Central dock bar widget."""

    def __init__(self, parent, config: DockConfig):
        super().__init__(parent)
        self.config = config
        self.setObjectName("DockBar")
        self.pinned_icons = []
        self.running_icons = []
        self.setup_layout()
        self.load_pinned_apps()

    def setup_layout(self):
        """Create layout."""
        # Horizontal layout for bottom dock
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(
            self.config.appearance.padding,
            self.config.appearance.padding,
            self.config.appearance.padding,
            self.config.appearance.padding,
        )
        self.layout.setSpacing(self.config.appearance.icon_spacing)
        self.layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        logger.info("Dock bar layout created")

    def load_pinned_apps(self):
        """Load pinned apps from config and create icons."""
        for desktop_path in self.config.pinned_apps:
            app_entry = parse_desktop_file(desktop_path)
            if app_entry:
                app_entry.is_pinned = True
                icon = AppIcon(app_entry, self.config)
                self.layout.addWidget(icon)
                self.pinned_icons.append(icon)
                logger.info(f"Added pinned app: {app_entry.name}")
            else:
                logger.warning(f"Failed to load pinned app: {desktop_path}")

        # Add separator between pinned and running
        if self.pinned_icons:
            self.separator = SeparatorWidget()
            self.layout.addWidget(self.separator)

        if not self.pinned_icons:
            logger.warning("No pinned apps loaded")

    def mouseReleaseEvent(self, event):
        """Handle right-click on empty dock area."""
        if event.button() == Qt.MouseButton.RightButton:
            menu = create_dock_context_menu(self, self)
            menu.exec(event.globalPosition().toPoint())
        else:
            super().mouseReleaseEvent(event)

    def update_running_apps(self, apps: dict[str, list[int]]):
        """Update running indicators and running section."""
        # Update pinned icons
        for icon in self.pinned_icons:
            desktop_path = icon.app_entry.desktop_path
            if desktop_path in apps:
                icon.app_entry.is_running = True
                icon.app_entry.window_ids = apps[desktop_path]
            else:
                icon.app_entry.is_running = False
                icon.app_entry.window_ids = []
            icon.update()

        # Find unpinned running apps
        pinned_paths = {icon.app_entry.desktop_path for icon in self.pinned_icons}
        unpinned_running = {path: wids for path, wids in apps.items() if path not in pinned_paths}

        # Remove icons for apps that stopped running
        current_running_paths = {icon.app_entry.desktop_path for icon in self.running_icons}
        for path in list(current_running_paths):
            if path not in unpinned_running:
                # App stopped, remove icon
                for icon in list(self.running_icons):
                    if icon.app_entry.desktop_path == path:
                        self.layout.removeWidget(icon)
                        icon.deleteLater()
                        self.running_icons.remove(icon)
                        logger.info(f"Removed running icon: {path}")

        # Add icons for new running apps
        for path, window_ids in unpinned_running.items():
            # Check if already in running section
            if any(icon.app_entry.desktop_path == path for icon in self.running_icons):
                continue

            # Parse desktop file and create icon
            app_entry = parse_desktop_file(path)
            if app_entry:
                app_entry.is_running = True
                app_entry.window_ids = window_ids
                icon = AppIcon(app_entry, self.config)
                self.layout.addWidget(icon)
                self.running_icons.append(icon)
                logger.info(f"Added running icon: {app_entry.name}")

    def paintEvent(self, event):
        """Custom paint: rounded rectangle background."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Background color with transparency
        bg_color = QColor(self.config.appearance.background_color)
        bg_color.setAlpha(int(self.config.transparency * 255))

        # Border color
        border_color = QColor(255, 255, 255, 30)

        # Draw rounded rectangle
        painter.setPen(QPen(border_color, 1))
        painter.setBrush(QBrush(bg_color))
        painter.drawRoundedRect(
            self.rect(),
            self.config.appearance.border_radius,
            self.config.appearance.border_radius,
        )
