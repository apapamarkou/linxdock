"""Window preview thumbnails."""

import logging

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPainter, QPixmap
from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget

try:
    import Xlib
    import Xlib.display
    import Xlib.error

    HAS_XLIB = True
except ImportError:
    HAS_XLIB = False
    Xlib = None
    Xlib.error = None

from .config import DockConfig

logger = logging.getLogger(__name__)


def capture_window_thumbnail(
    window_id: int, max_width: int = 300, max_height: int = 200
) -> QPixmap | None:
    """Capture window thumbnail using X11.

    Args:
        window_id: X11 window ID
        max_width: Maximum thumbnail width
        max_height: Maximum thumbnail height

    Returns:
        QPixmap thumbnail or None on failure
    """
    if not HAS_XLIB:
        logger.warning("python-xlib not available, cannot capture thumbnail")
        return None

    try:
        display = Xlib.display.Display()
        window = display.create_resource_object("window", window_id)

        # Get window geometry
        geom = window.get_geometry()
        width = geom.width
        height = geom.height

        # TODO: Actual window capture requires XComposite extension
        # For now, return a placeholder pixmap
        logger.debug(f"Window {window_id}: {width}x{height}")

        # Create placeholder pixmap
        pixmap = QPixmap(max_width, max_height)
        pixmap.fill(QColor(60, 60, 80))

        painter = QPainter(pixmap)
        painter.setPen(QColor(255, 255, 255, 100))
        painter.drawText(
            pixmap.rect(),
            Qt.AlignmentFlag.AlignCenter,
            f"Window {window_id}\n{width}x{height}",
        )
        painter.end()

        return pixmap

    except Xlib.error.XError as e:
        logger.error(f"Failed to capture window {window_id}: {e}")
        return None


class WindowPreview(QWidget):
    """Window preview tooltip widget."""

    def __init__(self, window_id: int, title: str, config: DockConfig):
        super().__init__(
            None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint
        )
        self.window_id = window_id
        self.title_text = title
        self.config = config
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setup_ui()

    def setup_ui(self):
        """Create preview UI."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)

        # Thumbnail
        self.thumbnail_label = QLabel()
        self.thumbnail_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pixmap = capture_window_thumbnail(self.window_id)
        if pixmap:
            self.thumbnail_label.setPixmap(pixmap)
        else:
            self.thumbnail_label.setText("No preview available")
            self.thumbnail_label.setStyleSheet("color: rgba(255, 255, 255, 150);")
        layout.addWidget(self.thumbnail_label)

        # Title
        self.title_label = QLabel(
            self.title_text[:30] + ("..." if len(self.title_text) > 30 else "")
        )
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setStyleSheet("color: white; font-size: 11px;")
        layout.addWidget(self.title_label)

        # Style
        self.setStyleSheet("""
            QWidget {
                background-color: rgba(30, 30, 46, 240);
                border-radius: 8px;
                border: 1px solid rgba(255, 255, 255, 50);
            }
        """)

    def refresh_thumbnail(self):
        """Refresh window thumbnail."""
        pixmap = capture_window_thumbnail(self.window_id)
        if pixmap:
            self.thumbnail_label.setPixmap(pixmap)
