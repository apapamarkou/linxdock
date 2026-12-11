"""In-surface tooltips that avoid native tooltip windows under layer-shell."""

from PyQt6.QtCore import QEvent, QObject, QPoint, Qt, QTimer
from PyQt6.QtWidgets import QLabel, QWidget

from . import layer_shell

TOOLTIP_DELAY_MS = 500
# Space reserved above the zoomed icons so tooltips fit without overlapping.
TOOLTIP_HEADROOM = 44


def layer_shell_active() -> bool:
    return layer_shell.layer_shell_active()


def _dock_scale(host: QWidget, target: QWidget) -> float:
    """Current zoom scale of ``target`` when ``host`` is a zooming dock bar."""
    try:
        idx = host._icon_slots().index(target)
        return max(1.0, float(host._scales[idx]))
    except (AttributeError, ValueError, IndexError, TypeError):
        return 1.0


class InlineTooltip(QLabel):
    """Child-widget tooltip drawn inside its parent surface (no window flags)."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setStyleSheet(
            "QLabel { background: rgba(30,30,46,240); color: white;"
            " border: 1px solid rgba(255,255,255,50); border-radius: 6px;"
            " padding: 3px 8px; }"
        )
        self.hide()

    def show_for(self, target: QWidget, text: str) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        self.setText(text)
        self.adjustSize()
        bottom = target.mapTo(parent, QPoint(target.width() // 2, target.height()))
        x = bottom.x() - self.width() // 2
        painted_h = int(target.height() * _dock_scale(parent, target))
        y = bottom.y() - painted_h - self.height() - 14
        x = max(0, min(x, parent.width() - self.width()))
        y = max(0, min(y, parent.height() - self.height()))
        self.move(x, y)
        self.raise_()
        self.show()


class _TooltipFilter(QObject):
    def __init__(self, widget: QWidget, text: str, host_is_parent: bool):
        super().__init__(widget)
        self._widget = widget
        self.text = text
        self._host_is_parent = host_is_parent
        self._tip: InlineTooltip | None = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(TOOLTIP_DELAY_MS)
        self._timer.timeout.connect(self._show)

    def _host(self) -> QWidget | None:
        if self._host_is_parent:
            return self._widget.parentWidget()
        return self._widget.window()

    def _show(self) -> None:
        host = self._host()
        if host is None:
            return
        if self._tip is None or self._tip.parentWidget() is not host:
            self._tip = InlineTooltip(host)
        self._tip.show_for(self._widget, self.text)

    def hide(self) -> None:
        self._timer.stop()
        if self._tip is not None:
            self._tip.hide()

    def eventFilter(self, obj, event):  # noqa: N802
        t = event.type()
        if not layer_shell_active():
            return False  # native tooltip handles it
        if self._widget.toolTip():
            self._widget.setToolTip("")  # layer-shell came up after install
        if t == QEvent.Type.Enter:
            self._timer.start()
        elif t in (QEvent.Type.Leave, QEvent.Type.MouseButtonPress):
            self.hide()
        elif t == QEvent.Type.ToolTip:
            return True
        return False


def install_tooltip(widget: QWidget, text: str, host_is_parent: bool = False) -> None:
    """Show ``text`` on hover: inline under layer-shell, native otherwise.

    The choice is made at hover time, since widgets may be created before
    layer-shell is applied; native tooltip windows under layer-shell become
    full-screen surfaces.
    """
    widget.setToolTip("" if layer_shell_active() else text)
    flt = getattr(widget, "_inline_tooltip_filter", None)
    if flt is None:
        flt = _TooltipFilter(widget, text, host_is_parent)
        widget._inline_tooltip_filter = flt
        widget.installEventFilter(flt)
    else:
        flt.text = text
