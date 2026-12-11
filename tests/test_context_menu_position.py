"""Tests for Req 11: context menu opens at the cursor position (not widget centre).

Validates: Requirements 11.1, 11.2
"""

from unittest.mock import patch, MagicMock
from PyQt6.QtCore import QPoint
from PyQt6.QtWidgets import QWidget


class _FakeDockWindow:
    """Minimal stand-in for DockWindow with local_to_screen."""

    def __init__(self, widget):
        self._widget = widget

    def local_to_screen(self, pt: QPoint) -> QPoint:
        return self._widget.mapToGlobal(pt)


class _FakeDockBar(QWidget):
    """Minimal DockBar-like widget with _icon_slots so _dock_bar_of() recognises it."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._icon_slots = []
        # Minimal config stub
        self.config = MagicMock()
        self.config.pinned_apps = []
        self.config.pinned_home_folders = []
        self.resize(400, 60)
        self.move(200, 500)

    def window(self):
        return _FakeDockWindow(self)


# ---------------------------------------------------------------------------
# Wayland path: anchor is the click position, not the widget centre
# ---------------------------------------------------------------------------


def test_dock_context_menu_uses_click_pos_not_centre(qapp_session):
    """On the Wayland overlay path the anchor must equal click_pos, not the centre."""
    from linxdock.context_menu import create_dock_context_menu

    dock_bar = _FakeDockBar()
    dock_bar.show()
    qapp_session.processEvents()

    # A click position that is NOT the widget centre
    widget_centre = dock_bar.mapToGlobal(dock_bar.rect().center())
    click_pos = widget_centre + QPoint(42, 0)

    captured_anchors = []

    def fake_show_overlay(items, anchor, parent_widget, dock_window=None):
        captured_anchors.append(anchor)

    with (
        patch("linxdock.layer_shell.layer_shell_active", return_value=True),
        patch(
            "linxdock.context_menu._show_overlay_menu", side_effect=fake_show_overlay
        ),
    ):
        result = create_dock_context_menu(dock_bar, dock_bar, click_pos=click_pos)

    assert result is None, "Wayland path must return None"
    assert len(captured_anchors) == 1
    anchor = captured_anchors[0]
    assert anchor == click_pos, (
        f"Menu anchored at {anchor}, expected click_pos={click_pos}. "
        "Menu must open at the cursor, not at the widget centre."
    )

    dock_bar.close()


def test_dock_context_menu_fallback_to_centre_when_no_click_pos(qapp_session):
    """Without click_pos the overlay uses the widget centre as anchor."""
    from linxdock.context_menu import create_dock_context_menu

    # parent and a real QWidget window so mapTo() works
    parent = QWidget()
    parent.resize(400, 60)
    parent.move(200, 500)
    parent.show()
    qapp_session.processEvents()
    parent._icon_slots = []

    # The fallback path maps parent's centre through the window's local_to_screen.
    # Use a real QWidget as the window stub so mapTo() accepts it.
    win = QWidget()
    win.resize(400, 60)
    win.move(200, 500)
    expected_centre = win.mapToGlobal(parent.mapTo(win, parent.rect().center()))

    captured_anchors = []

    def fake_show_overlay(items, anchor, parent_widget, dock_window=None):
        captured_anchors.append(anchor)

    # Monkey-patch local_to_screen onto the window widget
    win.local_to_screen = lambda pt: win.mapToGlobal(pt)

    with (
        patch.object(parent, "window", return_value=win),
        patch("linxdock.layer_shell.layer_shell_active", return_value=True),
        patch(
            "linxdock.context_menu._show_overlay_menu", side_effect=fake_show_overlay
        ),
    ):
        result = create_dock_context_menu(parent, parent)

    assert result is None
    assert len(captured_anchors) == 1
    assert captured_anchors[0] == expected_centre

    parent.close()
    win.close()


# ---------------------------------------------------------------------------
# X11 path: QMenu is returned and caller must exec() it at globalPos
# ---------------------------------------------------------------------------


def test_dock_context_menu_x11_returns_qmenu(qapp_session):
    """On the X11 path create_dock_context_menu returns a QMenu for the caller."""
    from PyQt6.QtWidgets import QMenu
    from linxdock.context_menu import create_dock_context_menu

    dock_bar = _FakeDockBar()
    dock_bar.show()
    qapp_session.processEvents()

    with patch("linxdock.layer_shell.layer_shell_active", return_value=False):
        menu = create_dock_context_menu(dock_bar, dock_bar, click_pos=QPoint(300, 500))

    assert isinstance(menu, QMenu), "X11 path must return a QMenu"
    menu.deleteLater()
    dock_bar.close()


def test_dock_context_menu_x11_different_click_positions_return_menu(qapp_session):
    """X11 path is unaffected by different click_pos values — always returns QMenu."""
    from PyQt6.QtWidgets import QMenu
    from linxdock.context_menu import create_dock_context_menu

    dock_bar = _FakeDockBar()
    dock_bar.show()
    qapp_session.processEvents()

    for x_offset in (0, 50, 150, 300):
        pos = QPoint(x_offset, 500)
        with patch("linxdock.layer_shell.layer_shell_active", return_value=False):
            menu = create_dock_context_menu(dock_bar, dock_bar, click_pos=pos)
        assert isinstance(menu, QMenu)
        menu.deleteLater()

    dock_bar.close()


# ---------------------------------------------------------------------------
# Properties feature removed (Req 6.1, 6.2)
# ---------------------------------------------------------------------------
def _fake_icon(qapp_session):
    from linxdock.context_menu import create_icon_context_menu  # noqa: F401

    icon = QWidget()
    app = MagicMock()
    app.window_ids = []
    app.window_titles = {}
    app.actions = {}
    app.is_running = False
    app.is_pinned = True
    icon.app_entry = app
    icon.launch_app = lambda: None
    return icon


def _labels(items):
    return [i[0] for i in items if isinstance(i, tuple)]


def test_icon_menu_has_no_properties_in_overlay_mode(qapp_session):
    """Validates: Requirements 6.1"""
    from linxdock.context_menu import create_icon_context_menu

    icon = _fake_icon(qapp_session)
    win = QWidget()
    win.local_to_screen = lambda pt: pt
    captured = []
    with (
        patch("linxdock.layer_shell.layer_shell_active", return_value=True),
        patch.object(icon, "window", return_value=win),
        patch(
            "linxdock.context_menu._show_overlay_menu",
            side_effect=lambda items, *a, **k: captured.append(items),
        ),
    ):
        create_icon_context_menu(icon, icon)
    labels = _labels(captured[0])
    assert labels and not any("propert" in label.lower() for label in labels)


def test_icon_menu_has_no_properties_in_native_mode(qapp_session):
    """Validates: Requirements 6.1"""
    from linxdock.context_menu import create_icon_context_menu

    icon = _fake_icon(qapp_session)
    with patch("linxdock.layer_shell.layer_shell_active", return_value=False):
        menu = create_icon_context_menu(icon, icon)
    texts = [a.text() for a in menu.actions()]
    assert texts and not any("propert" in t.lower() for t in texts)


def test_dialog_runner_rejects_properties(capsys):
    """Validates: Requirements 6.2"""
    from linxdock import dialog_runner

    assert not hasattr(dialog_runner, "run_properties")
    with patch("PyQt6.QtWidgets.QApplication"):
        assert dialog_runner.main(["properties", "/tmp/x.desktop"]) == 2
    assert "unknown dialog: properties" in capsys.readouterr().err
