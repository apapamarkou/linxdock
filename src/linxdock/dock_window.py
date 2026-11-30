"""Main dock window."""

import logging

from PyQt6.QtCore import Qt

logger = logging.getLogger(__name__)
from PyQt6.QtGui import QScreen
from PyQt6.QtWidgets import QMainWindow

from .config import DockConfig
from .dock_bar import DockBar
from .task_manager import TaskManager


class DockWindow(QMainWindow):
    """Main dock window (frameless, always-on-top, transparent)."""

    def __init__(self, config: DockConfig):
        super().__init__()
        self.config = config
        self.setup_window()
        self.setup_ui()
        self.position_dock()

        # Start task manager
        self.task_manager = TaskManager(self)
        self.task_manager.running_apps_changed.connect(self.handle_running_apps_changed)
        self.task_manager.start()
        logger.info("Task manager started")

    def setup_window(self):
        """Configure window flags and attributes."""
        # Frameless window
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool  # Don't show in taskbar
        )

        # Transparent background
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)

        # Set window opacity
        self.setWindowOpacity(self.config.transparency)

        logger.info("Window flags and attributes set")

    def setup_ui(self):
        """Create dock bar widget."""
        self.dock_bar = DockBar(self, self.config)
        self.setCentralWidget(self.dock_bar)
        logger.info("Dock bar created")

    def position_dock(self):
        """Position dock at screen edge based on config."""
        # Get primary screen
        screen = self.screen()
        if not screen:
            screen = (
                QScreen.primaryScreen() if hasattr(QScreen, "primaryScreen") else None
            )
        if not screen:
            logger.error("No screen found")
            return

        geometry = screen.geometry()

        # Calculate dock size
        if self.config.position == "bottom":
            dock_width = geometry.width()
            dock_height = (
                self.config.icon_size + (self.config.appearance.padding * 2) + 20
            )
            dock_x = geometry.x()
            dock_y = geometry.y() + geometry.height() - dock_height
        elif self.config.position == "left":
            dock_width = (
                self.config.icon_size + (self.config.appearance.padding * 2) + 20
            )
            dock_height = geometry.height()
            dock_x = geometry.x()
            dock_y = geometry.y()
        else:  # right
            dock_width = (
                self.config.icon_size + (self.config.appearance.padding * 2) + 20
            )
            dock_height = geometry.height()
            dock_x = geometry.x() + geometry.width() - dock_width
            dock_y = geometry.y()

        self.setGeometry(dock_x, dock_y, dock_width, dock_height)
        logger.info(
            f"Dock positioned at {self.config.position}: {dock_x},{dock_y} {dock_width}x{dock_height}"
        )

    def handle_running_apps_changed(self, apps: dict[str, list[int]]):
        """Handle running apps changed signal.

        Args:
            apps: Dict mapping desktop_path to window IDs
        """
        # Store previous state to detect launches
        if not hasattr(self, '_previous_apps'):
            self._previous_apps = {}

        # Detect newly launched apps
        if self.config.bounce_on_launch:
            for desktop_path, window_ids in apps.items():
                if desktop_path not in self._previous_apps and window_ids:
                    # App just launched
                    # Find icon and trigger bounce
                    for icon in self.dock_bar.pinned_icons:
                        if icon.app_entry.desktop_path == desktop_path:
                            icon.start_bounce()
                            break

        self._previous_apps = apps.copy()

        # Forward to dock_bar
        self.dock_bar.update_running_apps(apps)

    def closeEvent(self, event):
        """Clean up on close."""
        if hasattr(self, 'task_manager'):
            self.task_manager.stop()
            self.task_manager.wait()  # Wait for thread to finish
        super().closeEvent(event)