"""Main dock window."""

import logging

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QScreen
from PyQt6.QtWidgets import QMainWindow

from .config import DockConfig
from .dock_bar import DockBar


class DockWindow(QMainWindow):
    """Main dock window (frameless, always-on-top, transparent)."""

    def __init__(self, config: DockConfig):
        super().__init__()
        self.config = config
        self.setup_window()
        self.setup_ui()
        self.position_dock()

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

        logging.info("Window flags and attributes set")

    def setup_ui(self):
        """Create dock bar widget."""
        self.dock_bar = DockBar(self, self.config)
        self.setCentralWidget(self.dock_bar)
        logging.info("Dock bar created")

    def position_dock(self):
        """Position dock at screen edge based on config."""
        # Get primary screen
        screen = self.screen()
        if not screen:
            screen = (
                QScreen.primaryScreen() if hasattr(QScreen, "primaryScreen") else None
            )
        if not screen:
            logging.error("No screen found")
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
        logging.info(
            f"Dock positioned at {self.config.position}: {dock_x},{dock_y} {dock_width}x{dock_height}"
        )
