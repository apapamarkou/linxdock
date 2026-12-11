"""Full-screen transparent OVERLAY surface that hosts one popup widget (Wayland/layer-shell)."""

import logging

from PyQt6.QtCore import QEvent, QPoint, QRect, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QRegion
from PyQt6.QtWidgets import QWidget

logger = logging.getLogger(__name__)

# Module-level singleton — only one non-preview popup at a time.
# Preview popups are managed by their owning AppIcon and are excluded from
# this singleton so that opening a menu or chooser does not evict a preview
# that belongs to a different icon (which would fire a spurious leave/enter
# cycle and reset the zoom animation).
_current_popup: "OverlayPopup | None" = None


def _close_current():
    global _current_popup
    if _current_popup is not None:
        try:
            _current_popup.close()
        except RuntimeError:
            # Qt C++ object already destroyed (e.g. deleteLater has fired)
            pass
        _current_popup = None


class OverlayPopup(QWidget):
    """Full-screen transparent layer-shell OVERLAY surface hosting one popup widget."""

    closed = pyqtSignal()
    first_painted = pyqtSignal()

    def __init__(
        self,
        content: QWidget,
        anchor_global: QPoint,
        screen,
        placement: str,
        is_preview: bool = False,
        dock_window=None,
    ):
        global _current_popup
        # Only evict the existing popup when this is a non-preview (menu/chooser).
        # Preview popups are display-only overlays owned by their AppIcon; closing
        # another icon's preview here would trigger a spurious leave/enter cycle
        # that resets the zoom animation.
        if not is_preview:
            _close_current()

        super().__init__(None, Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)

        self._content = content
        self._is_preview = is_preview
        self._painted = False
        # Optional callable used for user dismissals (outside click, Esc,
        # focus loss) so the owner can animate before closing.
        self.dismiss_handler = None
        content.setParent(self)

        screen_size = screen.size()
        screen_w, screen_h = screen_size.width(), screen_size.height()
        self.resize(screen_size)
        self.setFixedSize(screen_size)

        # Position content relative to anchor (anchor is already in screen coords)
        # ensurePolished() forces the style + layout computation so that
        # adjustSize() returns a correct non-zero size before the widget is shown.
        content.ensurePolished()
        content.adjustSize()
        cw, ch = content.width(), content.height()
        # Fallback: if adjustSize() returned 0 (layout not yet computed), use sizeHint
        if cw == 0 or ch == 0:
            hint = content.sizeHint()
            cw, ch = hint.width(), hint.height()
            content.resize(cw, ch)
            logger.warning(
                "OverlayPopup: adjustSize() returned 0x0, using sizeHint %dx%d", cw, ch
            )
        ax = anchor_global.x()
        ay = anchor_global.y()

        if placement == "above":
            panel_top = dock_window.panel_top_in_screen() if dock_window else ay
            bottom = panel_top - 8
            x = ax - cw // 2
            y = bottom - ch
        elif placement == "below":
            x = ax - cw // 2
            y = ay + 8
        elif placement == "left":
            x = ax - cw - 8
            y = ay - ch // 2
        else:  # right
            x = ax + 8
            y = ay - ch // 2

        # Clamp inside screen
        x = max(8, min(x, screen_w - cw - 8))
        y = max(8, min(y, screen_h - ch - 8))
        content.move(x, y)

        logger.info(
            "OverlayPopup: anchor=%s screen=%s content=%s final=(%d,%d)",
            anchor_global,
            screen_size,
            content.size(),
            x,
            y,
        )

        if is_preview:
            # Let all mouse events fall through to the dock beneath the preview so
            # the dock does not receive synthetic leave/enter events when the popup
            # appears.  The mask still limits painting to the content rectangle.
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self.setMask(QRegion(QRect(x, y, cw, ch)))

        # Apply layer-shell overlay
        self.winId()
        from .layer_shell import apply_overlay

        ok = apply_overlay(self.windowHandle())
        if not ok:
            logger.warning(
                "apply_overlay failed; falling back to plain top-level widget"
            )
            self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool)

        if not is_preview:
            _current_popup = self
        self.show()
        logger.info(
            "overlay popup: shown via %s", "overlay" if ok else "native fallback"
        )

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 1))
        p.end()
        if not self._painted:
            self._painted = True
            self.first_painted.emit()

    def _dismiss(self):
        if self.dismiss_handler is not None:
            handler, self.dismiss_handler = self.dismiss_handler, None
            handler()
        else:
            self.close()

    def mousePressEvent(self, event):
        if not self._is_preview and not self._content.geometry().contains(event.pos()):
            self._dismiss()
        else:
            super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self._dismiss()
        else:
            super().keyPressEvent(event)

    def changeEvent(self, event):
        # Preview popups are display-only overlays — don't dismiss them on focus loss.
        # Non-preview popups (menus, choosers) should close when they lose focus.
        if event.type() == QEvent.Type.WindowDeactivate and not self._is_preview:
            self._dismiss()
        super().changeEvent(event)

    def close(self):
        global _current_popup
        if _current_popup is self:
            _current_popup = None
        self.dismiss_handler = None
        try:
            self.closed.emit()
            self._content.deleteLater()
            self.deleteLater()
            super().close()
        except RuntimeError:
            # Underlying C++ window already gone — nothing to clean up
            pass
