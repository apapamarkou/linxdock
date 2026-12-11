"""Test that the dock Preferences menu action opens via open_preferences_dialog."""

from unittest.mock import MagicMock, patch


def _make_dock_bar():
    db = MagicMock()
    db.config.pinned_apps = []
    db.config.pinned_home_folders = set()
    db._icon_slots.return_value = []
    return db


def _capture_prefs_callback_x11(dock_bar, parent):
    """Return the _prefs callback wired to the Preferences menu action (X11 path)."""
    action_mocks = []

    def _add_action_side(*args):
        m = MagicMock()
        action_mocks.append((args, m))
        return m

    mock_menu_instance = MagicMock()
    mock_menu_instance.addAction.side_effect = _add_action_side

    with (
        patch("linxdock.layer_shell.layer_shell_active", return_value=False),
        patch("linxdock.context_menu.QMenu", return_value=mock_menu_instance),
        patch("linxdock.context_menu.QIcon"),
    ):
        from linxdock.context_menu import create_dock_context_menu

        create_dock_context_menu(dock_bar, parent)

    for args, action_mock in action_mocks:
        if args[-1] == "Preferences":
            return action_mock.triggered.connect.call_args[0][0]
    return None


def _capture_prefs_callback_layer_shell(dock_bar, parent):
    """Return the _prefs callback from the overlay menu items (layer-shell path)."""
    captured_items = []

    def fake_show_overlay(items, anchor, pw, dock_window=None):
        captured_items.extend(items)

    with (
        patch("linxdock.layer_shell.layer_shell_active", return_value=True),
        patch(
            "linxdock.context_menu._show_overlay_menu", side_effect=fake_show_overlay
        ),
    ):
        from linxdock.context_menu import create_dock_context_menu

        create_dock_context_menu(dock_bar, parent, click_pos=MagicMock())

    for item in captured_items:
        if isinstance(item, tuple) and item[0] == "Preferences":
            return item[1]
    return None


import pytest


@pytest.fixture(autouse=True)
def _reset_singleton():
    from linxdock import context_menu as cm

    for a in ("_proc", "_dialog"):
        if hasattr(cm.open_preferences_dialog, a):
            delattr(cm.open_preferences_dialog, a)
    yield
    for a in ("_proc", "_dialog"):
        if hasattr(cm.open_preferences_dialog, a):
            delattr(cm.open_preferences_dialog, a)


def test_preferences_action_x11_first_open_then_second_raises_existing():
    """X11: first open creates one dialog; second open raises it, no duplicate."""
    parent = MagicMock()
    dock_bar = _make_dock_bar()
    cb = _capture_prefs_callback_x11(dock_bar, parent)
    assert cb is not None, "Preferences action not found in X11 menu"

    with (
        patch("linxdock.layer_shell.layer_shell_active", return_value=False),
        patch("linxdock.preferences.PreferencesDialog") as dlg_cls,
    ):
        cb()
        assert dlg_cls.call_count == 1
        dlg = dlg_cls.return_value
        dlg.show.assert_called_once()
        cb()
        assert dlg_cls.call_count == 1
        dlg.raise_.assert_called()
        dlg.activateWindow.assert_called()


def test_preferences_action_layer_shell_first_and_second_open():
    """Layer-shell: first open spawns child; second open does not spawn again."""
    parent = MagicMock()
    parent.window.return_value = MagicMock()
    dock_bar = _make_dock_bar()
    cb = _capture_prefs_callback_layer_shell(dock_bar, parent)
    assert cb is not None, "Preferences item not found in overlay menu"

    proc = MagicMock()
    with (
        patch("linxdock.layer_shell.layer_shell_active", return_value=True),
        patch("linxdock.dialog_runner.spawn_dialog", return_value=proc) as spawn,
    ):
        cb()
        spawn.assert_called_once_with("preferences")
        cb()
        spawn.assert_called_once()


def test_preferences_layer_shell_spawn_failure_allows_retry():
    """A failed spawn (None) is not cached, so the next open tries again."""
    from linxdock.context_menu import open_preferences_dialog

    with (
        patch("linxdock.layer_shell.layer_shell_active", return_value=True),
        patch("linxdock.dialog_runner.spawn_dialog", return_value=None) as spawn,
    ):
        open_preferences_dialog(_make_dock_bar(), MagicMock())
        open_preferences_dialog(_make_dock_bar(), MagicMock())
        assert spawn.call_count == 2


def test_spawn_dialog_failure_is_logged_and_returns_none():
    """spawn_dialog logs an error and returns None when the process won't start."""
    from linxdock import dialog_runner

    with (
        patch("PyQt6.QtCore.QProcess") as qproc,
        patch.object(dialog_runner, "logger") as log,
    ):
        qproc.return_value.waitForStarted.return_value = False
        assert dialog_runner.spawn_dialog("preferences") is None
        log.error.assert_called_once()
        assert "preferences" in log.error.call_args[0][0]
