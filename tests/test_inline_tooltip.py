"""Tests for inline_tooltip: layer-shell inline tooltips vs native tooltips."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from unittest.mock import patch
import pytest
from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QHelpEvent, QMouseEvent
from PyQt6.QtWidgets import QApplication, QWidget
from linxdock import inline_tooltip
from linxdock.inline_tooltip import InlineTooltip, install_tooltip


@pytest.fixture
def host(qapp_session):
    w = QWidget()
    w.resize(300, 200)
    child = QWidget(w)
    child.setGeometry(50, 50, 40, 40)
    w.show()
    yield w, child
    w.close()
    w.deleteLater()
    QApplication.processEvents()


def _send(widget, etype):
    QApplication.sendEvent(widget, QEvent(etype))


def _tips(win):
    return win.findChildren(InlineTooltip)


def test_native_when_not_layer_shell(host):
    _, child = host
    with patch.object(inline_tooltip, "layer_shell_active", return_value=False):
        install_tooltip(child, "Hello")
    assert child.toolTip() == "Hello"
    flt = child._inline_tooltip_filter
    ev = QHelpEvent(QEvent.Type.ToolTip, QPoint(1, 1), QPoint(1, 1))
    with patch.object(inline_tooltip, "layer_shell_active", return_value=False):
        assert flt.eventFilter(child, ev) is False


def test_layer_shell_activated_after_install_goes_inline(host):
    _, child = host
    with patch.object(inline_tooltip, "layer_shell_active", return_value=False):
        install_tooltip(child, "Hello")
    flt = child._inline_tooltip_filter
    ev = QHelpEvent(QEvent.Type.ToolTip, QPoint(1, 1), QPoint(1, 1))
    with patch.object(inline_tooltip, "layer_shell_active", return_value=True):
        assert flt.eventFilter(child, ev) is True
        assert child.toolTip() == ""
        _send(child, QEvent.Type.Enter)
        assert flt._timer.isActive()
        flt._timer.stop()


def test_layer_shell_no_native_tooltip_and_swallows_event(host):
    win, child = host
    child.setToolTip("old")
    with patch.object(inline_tooltip, "layer_shell_active", return_value=True):
        install_tooltip(child, "Hello")
    assert child.toolTip() == ""
    flt = child._inline_tooltip_filter
    ev = QHelpEvent(QEvent.Type.ToolTip, QPoint(1, 1), QPoint(1, 1))
    with patch.object(inline_tooltip, "layer_shell_active", return_value=True):
        assert flt.eventFilter(child, ev) is True


def test_layer_shell_enter_shows_child_tip_leave_hides(host):
    with patch.object(inline_tooltip, "layer_shell_active", return_value=True):
        win, child = host
        install_tooltip(child, "Hello")
        flt = child._inline_tooltip_filter
        _send(child, QEvent.Type.Enter)
        assert flt._timer.isActive()
        assert flt._timer.interval() == 500
        assert not _tips(win)
        flt._timer.stop()
        flt._show()  # simulate the 500 ms delay elapsing
        tip = _tips(win)[0]
        assert tip.isVisible()
        assert tip.text() == "Hello"
        assert tip.parentWidget() is win
        assert not tip.isWindow()
        _send(child, QEvent.Type.Leave)
        assert not tip.isVisible()


def test_layer_shell_mouse_press_hides_tip_and_cancels_timer(host):
    with patch.object(inline_tooltip, "layer_shell_active", return_value=True):
        win, child = host
        install_tooltip(child, "Hello")
        flt = child._inline_tooltip_filter
        flt._show()
        tip = _tips(win)[0]
        assert tip.isVisible()
        press = QMouseEvent(
            QEvent.Type.MouseButtonPress,
            QPointF(5, 5),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        flt.eventFilter(child, press)
        assert not tip.isVisible()
        flt._timer.start()
        flt.eventFilter(child, press)
        assert not flt._timer.isActive()


def test_reinstall_updates_text_without_second_filter(host):
    _, child = host
    with patch.object(inline_tooltip, "layer_shell_active", return_value=True):
        install_tooltip(child, "A")
        flt = child._inline_tooltip_filter
        install_tooltip(child, "B")
    assert child._inline_tooltip_filter is flt
    assert flt.text == "B"
