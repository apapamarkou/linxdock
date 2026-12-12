"""Classic macOS-style cartoon smoke-cloud "poof" played at the drop point."""

import math

from PyQt6.QtCore import QPoint, QPointF, QRect, Qt, QVariantAnimation
from PyQt6.QtGui import QColor, QPainter, QRadialGradient, QRegion
from PyQt6.QtWidgets import QApplication, QWidget

POOF_FRAMES = 5
POOF_DURATION_MS = 500

# (ring distance, blob radius, centre blob radius, alpha) as fractions of size,
# one row per frame: cloud puffs up, then breaks apart and dissipates.
_FRAMES = [
    (0.16, 0.20, 0.22, 1.0),
    (0.26, 0.24, 0.26, 1.0),
    (0.36, 0.26, 0.24, 1.0),
    (0.50, 0.19, 0.0, 0.85),
    (0.62, 0.12, 0.0, 0.45),
]
_RING_BLOBS = 7


def cloud_blobs(frame: int, size: float) -> list[tuple[float, float, float]]:
    """Return (dx, dy, radius) circles forming the cloud for *frame*."""
    dist, r, r_center, _ = _FRAMES[frame]
    blobs = []
    if r_center > 0:
        blobs.append((0.0, 0.0, r_center * size))
    for k in range(_RING_BLOBS):
        a = k * math.tau / _RING_BLOBS + 0.4
        # Uneven lumps make it look hand-drawn rather than a perfect ring.
        wobble = 1.0 + 0.18 * math.sin(k * 2.7 + frame)
        blobs.append(
            (
                math.cos(a) * dist * size * wobble,
                math.sin(a) * dist * size * wobble * 0.9,
                r * size * (0.85 + 0.3 * ((k * 5) % 3) / 2),
            )
        )
    return blobs


def paint_cloud(p: QPainter, cx: float, cy: float, size: float, frame: int) -> None:
    alpha = _FRAMES[frame][3]
    blobs = cloud_blobs(frame, size)
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setOpacity(alpha)
    # Pass 1: dark outline silhouette.
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(70, 72, 82))
    for dx, dy, r in blobs:
        p.drawEllipse(QPointF(cx + dx, cy + dy), r + 2.5, r + 2.5)
    # Pass 2: shaded fill, hiding interior outlines.
    for dx, dy, r in blobs:
        c = QPointF(cx + dx, cy + dy)
        g = QRadialGradient(c - QPointF(r * 0.3, r * 0.35), r * 1.3)
        g.setColorAt(0.0, QColor(255, 255, 255))
        g.setColorAt(0.6, QColor(232, 234, 240))
        g.setColorAt(1.0, QColor(168, 172, 186))
        p.setBrush(g)
        p.drawEllipse(c, r, r)
    p.restore()


_active: set = set()  # keeps top-level overlays alive until they finish


class PoofOverlay(QWidget):
    """Transparent, click-through window that plays the cloud once, then closes."""

    def __init__(self, global_center: QPoint, size: int, screen=None):
        super().__init__(None, Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self._size = float(size)
        self._frame = 0
        screen = (
            screen
            or QApplication.screenAt(global_center)
            or QApplication.primaryScreen()
        )
        geo = screen.geometry()
        self._cx = global_center.x() - geo.x()
        self._cy = global_center.y() - geo.y()
        self.setFixedSize(geo.size())

        extent = int(size * 1.2)
        self.setMask(
            QRegion(QRect(self._cx - extent, self._cy - extent, extent * 2, extent * 2))
        )

        self.winId()
        from .layer_shell import apply_overlay

        if not apply_overlay(self.windowHandle()):
            # Not on layer-shell: plain translucent tool window at the drop point.
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.Tool
                | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.WindowTransparentForInput
            )
            self.setFixedSize(extent * 2, extent * 2)
            self.setMask(QRegion())
            self.move(geo.x() + self._cx - extent, geo.y() + self._cy - extent)
            self._cx = self._cy = extent

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(POOF_DURATION_MS)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.valueChanged.connect(self._on_tick)
        self._anim.finished.connect(self.close)
        _active.add(self)
        self.show()
        self._anim.start()

    def closeEvent(self, event):
        _active.discard(self)
        super().closeEvent(event)

    def _on_tick(self, value):
        frame = min(POOF_FRAMES - 1, int(float(value) * POOF_FRAMES))
        if frame != self._frame:
            self._frame = frame
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 1))
        paint_cloud(p, self._cx, self._cy, self._size, self._frame)
        p.end()


def _show(global_center: QPoint, size: int, screen=None):
    try:
        return PoofOverlay(global_center, size, screen)
    except Exception:  # pragma: no cover - purely cosmetic
        import logging

        logging.getLogger(__name__).exception("poof overlay failed")
        return None


def play_poof_at_cursor(size: int, screen=None) -> None:
    """Show the cloud at the pointer position; failures never block removal.

    On Wayland, QCursor.pos() is stale once the pointer leaves our surfaces,
    so the position is asked from KWin when its backend is available.
    """
    from PyQt6.QtGui import QCursor

    from . import window_control
    from .sound import play_sound

    play_sound("poof.mp3")

    backend = getattr(window_control, "window_backend", None)
    query = getattr(backend, "query_cursor_pos", None)
    if QApplication.platformName().startswith("wayland") and query is not None:
        if query(lambda x, y: _show(QPoint(x, y), size)):
            return
    _show(QCursor.pos(), size, screen)
