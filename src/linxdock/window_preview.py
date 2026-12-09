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

from .config import DockConfig

logger = logging.getLogger(__name__)


def _is_wayland() -> bool:
    from PyQt6.QtGui import QGuiApplication

    return QGuiApplication.platformName() == "wayland"


def capture_window_thumbnail(
    window_id, max_width: int = 300, max_height: int = 200
) -> QPixmap | None:
    """Capture window thumbnail using X11. Returns None on Wayland or failure."""
    if _is_wayland():
        return None
    if not HAS_XLIB:
        return None
    try:
        wid = int(window_id)
        display = Xlib.display.Display()
        window = display.create_resource_object("window", wid)
        geom = window.get_geometry()
        width, height = geom.width, geom.height
        display.close()

        pixmap = QPixmap(max_width, max_height)
        pixmap.fill(QColor(60, 60, 80))
        painter = QPainter(pixmap)
        painter.setPen(QColor(255, 255, 255, 100))
        painter.drawText(
            pixmap.rect(),
            Qt.AlignmentFlag.AlignCenter,
            f"Window {wid}\n{width}x{height}",
        )
        painter.end()
        return pixmap
    except (RuntimeError, ValueError) as e:
        logger.debug(f"capture_window_thumbnail({window_id}): {e}")
        return None


class WindowPreview(QWidget):
    """Window preview tooltip widget.

    On Wayland: shows title only (no screenshot — Wayland forbids cross-process capture).
    On X11: shows a placeholder thumbnail.
    """

    def __init__(self, window_id, title: str, config: DockConfig):
        super().__init__(None, Qt.WindowType.FramelessWindowHint)
        self.window_id = window_id
        self.title_text = title
        self.config = config
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        short = self.title_text[:40] + ("…" if len(self.title_text) > 40 else "")
        self.title_label = QLabel(short)
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setStyleSheet(
            "color: white; font-size: 12px; font-weight: 500;"
        )
        layout.addWidget(self.title_label)

        # On Wayland, cross-process window capture is impossible; skip the thumbnail
        # entirely rather than showing a "(preview unavailable)" placeholder.
        if not _is_wayland():
            self.thumbnail_label = QLabel()
            self.thumbnail_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pixmap = capture_window_thumbnail(self.window_id)
            if pixmap:
                self.thumbnail_label.setPixmap(pixmap)
            else:
                self.thumbnail_label.setText("No preview available")
                self.thumbnail_label.setStyleSheet(
                    "color: rgba(255, 255, 255, 150); font-size: 10px;"
                )
            layout.addWidget(self.thumbnail_label)
        else:
            self.thumbnail_label = None

        self.setStyleSheet("""
            QWidget {
                background-color: rgba(30, 30, 46, 240);
                border-radius: 8px;
                border: 1px solid rgba(255, 255, 255, 50);
            }
        """)

    def refresh_thumbnail(self):
        if _is_wayland() or self.thumbnail_label is None:
            return
        pixmap = capture_window_thumbnail(self.window_id)
        if pixmap:
            self.thumbnail_label.setPixmap(pixmap)
