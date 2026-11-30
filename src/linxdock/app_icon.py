"""App icon widget."""

import logging
import shlex
import subprocess
from subprocess import SubprocessError

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QBrush, QColor, QPainter
from PyQt6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from .config import DockConfig
from .desktop_entry import AppEntry
from .icon_theme import get_icon

logger = logging.getLogger(__name__)


class AppIcon(QWidget):
    """Single application icon widget."""

    def __init__(self, app: AppEntry, config: DockConfig):
        super().__init__()
        self.app_entry = app
        self.config = config
        self.setObjectName("AppIcon")
        self.setup_ui()

    def setup_ui(self):
        """Create icon button and labels."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        # Icon button
        self.icon_button = QPushButton()
        self.icon_button.setObjectName("IconButton")
        self.icon_button.setFlat(True)
        self.icon_button.setFixedSize(self.config.icon_size, self.config.icon_size)

        # Load icon
        icon = get_icon(self.app_entry.icon_name, self.config.icon_size)
        self.icon_button.setIcon(icon)
        self.icon_button.setIconSize(
            QSize(self.config.icon_size - 8, self.config.icon_size - 8)
        )

        # Connect click
        self.icon_button.clicked.connect(self.launch_app)

        # Tooltip
        self.icon_button.setToolTip(self.app_entry.name)

        layout.addWidget(self.icon_button)

        # App label (optional, based on config)
        if self.config.show_labels:
            self.app_label = QLabel(self.app_entry.name[:10])  # Truncate
            self.app_label.setObjectName("AppLabel")
            self.app_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.app_label.setStyleSheet(
                f"color: white; font-size: {self.config.label_font_size}px;"
            )
            layout.addWidget(self.app_label)

        logger.debug(f"AppIcon created for {self.app_entry.name}")

    def launch_app(self):
        """Launch the application."""
        if not self.app_entry.exec_cmd:
            logger.warning(f"No Exec command for {self.app_entry.name}")
            return

        # Remove field codes (%f, %F, %u, %U, etc.) - simple approach
        cmd = self.app_entry.exec_cmd
        for field_code in [" %f", " %F", " %u", " %U", " %i", " %c", " %k"]:
            cmd = cmd.replace(field_code, "")

        try:
            # Launch without shell (safer)
            subprocess.Popen(shlex.split(cmd))
            logger.info(f"Launched {self.app_entry.name}: {cmd}")
        except (SubprocessError, OSError) as e:
            logger.error(f"Failed to launch {self.app_entry.name}: {e}")

    def mouseReleaseEvent(self, event):
        """Handle mouse clicks."""
        if event.button() == Qt.MouseButton.RightButton:
            # Right-click: show context menu (Phase 2 T5)
            from .context_menu import create_icon_context_menu

            menu = create_icon_context_menu(self, self)
            menu.exec(event.globalPosition().toPoint())
        else:
            super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        """Custom paint for running indicator."""
        super().paintEvent(event)

        # Draw running dot if app is running
        if self.app_entry.is_running:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)

            # Dot position (centered below icon)
            dot_x = self.width() // 2 - 2
            dot_y = self.height() - 6

            # Draw dot
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(255, 255, 255, 204)))
            painter.drawEllipse(dot_x, dot_y, 4, 4)
