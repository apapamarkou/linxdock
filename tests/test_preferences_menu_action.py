"""Test that the dock Preferences menu action calls QProcess.startDetached."""

from unittest.mock import MagicMock, patch


def _make_dock_bar():
    db = MagicMock()
    db.config.pinned_apps = []
    db.config.pinned_folders = {}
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


def test_preferences_action_x11_calls_qprocess_start_detached():
    """Preferences action (X11 path) calls QProcess.startDetached('linxdock-preferences', [])."""
    parent = MagicMock()
    parent.parent.return_value = None
    dock_bar = _make_dock_bar()

    prefs_callback = _capture_prefs_callback_x11(dock_bar, parent)
    assert prefs_callback is not None, "Preferences action not found in X11 menu"

    mock_qprocess = MagicMock()
    # _prefs does `from PyQt6.QtCore import QProcess` at call time, so inject
    # the mock into the already-imported PyQt6.QtCore module temporarily.
    import PyQt6.QtCore as qtcore_mod

    real_qprocess = qtcore_mod.QProcess
    try:
        qtcore_mod.QProcess = mock_qprocess
        prefs_callback()
    finally:
        qtcore_mod.QProcess = real_qprocess

    mock_qprocess.startDetached.assert_called_once_with("linxdock-preferences", [])


def test_preferences_action_layer_shell_calls_qprocess_start_detached():
    """Preferences action (Wayland/layer-shell path) calls QProcess.startDetached."""
    parent = MagicMock()
    parent.parent.return_value = None
    parent.window.return_value = MagicMock()
    dock_bar = _make_dock_bar()

    prefs_callback = _capture_prefs_callback_layer_shell(dock_bar, parent)
    assert prefs_callback is not None, "Preferences item not found in overlay menu"

    mock_qprocess = MagicMock()
    import PyQt6.QtCore as qtcore_mod

    real_qprocess = qtcore_mod.QProcess
    try:
        qtcore_mod.QProcess = mock_qprocess
        prefs_callback()
    finally:
        qtcore_mod.QProcess = real_qprocess

    mock_qprocess.startDetached.assert_called_once_with("linxdock-preferences", [])
