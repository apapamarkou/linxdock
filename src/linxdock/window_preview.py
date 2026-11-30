"""Window preview thumbnails (minimal placeholder for Phase 4)."""

import logging

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget

logger = logging.getLogger(__name__)


class WindowPreview(QWidget):
    """Window preview tooltip widget (placeholder)."""

    def __init__(self, window_id: int, title: str, config):
        super().__init__(None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint)
        self.window_id = window_id
        self.title_text = title
        self.config = config
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setup_ui()

    def setup_ui(self):
        """Create preview UI."""
        from PyQt6.QtWidgets import QLabel, QVBoxLayout

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)

        # Placeholder
        self.label = QLabel(f"Preview for {self.title_text}")
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setStyleSheet("color: rgba(255, 255, 255, 150);")
        layout.addWidget(self.label)

        # Style
        self.setStyleSheet("""
            QWidget {
                background-color: rgba(30, 30, 46, 240);
                border-radius: 8px;
                border: 1px solid rgba(255, 255, 255, 50);
            }
        """)


def capture_window_thumbnail(window_id: int, max_width: int = 300, max_height: int = 200):
    """Capture window thumbnail using X11 (placeholder)."""
    logger.debug(f"Window thumbnail capture not implemented yet for window {window_id}")
