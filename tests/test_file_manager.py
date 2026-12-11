"""Tests for linxdock.file_manager.open_uri."""

import sys
import types
from unittest.mock import Mock

from PyQt6.QtCore import Qt

from linxdock import file_manager
from linxdock.trash_icon import TrashIcon

URI = "trash:///"
ENV = "QT_WAYLAND_SHELL_INTEGRATION"


def _fake_gio(monkeypatch, app, launch_ok=True):
    """Install a fake gi.repository.Gio; returns the launch context mock."""
    context = Mock()
    gio = types.SimpleNamespace(
        AppInfo=types.SimpleNamespace(get_default_for_type=Mock(return_value=app)),
        AppLaunchContext=types.SimpleNamespace(new=Mock(return_value=context)),
    )
    repo = types.ModuleType("gi.repository")
    repo.Gio = gio
    gi = types.ModuleType("gi")
    gi.repository = repo
    monkeypatch.setitem(sys.modules, "gi", gi)
    monkeypatch.setitem(sys.modules, "gi.repository", repo)
    return gio, context


def test_gio_default_handler_used_first(monkeypatch):
    app = Mock()
    app.launch_uris.return_value = True
    gio, context = _fake_gio(monkeypatch, app)
    popen = Mock()
    monkeypatch.setattr(file_manager.subprocess, "Popen", popen)
    assert file_manager.open_uri(URI) is True
    gio.AppInfo.get_default_for_type.assert_called_once_with("inode/directory", False)
    app.launch_uris.assert_called_once_with([URI], context)
    context.unsetenv.assert_called_once_with(ENV)
    popen.assert_not_called()


def test_gio_no_default_app_falls_back_to_subprocess(monkeypatch):
    _fake_gio(monkeypatch, None)
    popen = Mock()
    monkeypatch.setattr(file_manager.subprocess, "Popen", popen)
    assert file_manager.open_uri(URI) is True
    assert popen.call_args[0][0] == ["gio", "open", URI]


def test_gio_launch_error_falls_back_to_subprocess(monkeypatch):
    app = Mock()
    app.launch_uris.side_effect = RuntimeError("boom")
    _fake_gio(monkeypatch, app)
    popen = Mock()
    monkeypatch.setattr(file_manager.subprocess, "Popen", popen)
    assert file_manager.open_uri(URI) is True
    assert popen.call_args[0][0] == ["gio", "open", URI]


def test_gio_import_error_returns_false(monkeypatch):
    monkeypatch.setitem(sys.modules, "gi", None)
    monkeypatch.setitem(sys.modules, "gi.repository", None)
    assert file_manager._open_with_gio_handler(URI) is False


def test_subprocess_launchers_get_env_without_shell_integration(monkeypatch):
    monkeypatch.setattr(file_manager, "_open_with_gio_handler", lambda uri: False)
    monkeypatch.setenv(ENV, "layer-shell")
    popen = Mock(side_effect=[FileNotFoundError, Mock()])
    monkeypatch.setattr(file_manager.subprocess, "Popen", popen)
    assert file_manager.open_uri(URI) is True
    for call in popen.call_args_list:
        assert ENV not in call[1]["env"]


# Entry points ------------------------------------------------------ #


def test_left_click_calls_open_uri(monkeypatch):
    from linxdock.dock_bar_mouse import DockBarMouseEvents

    open_uri = Mock(return_value=True)
    monkeypatch.setattr(file_manager, "open_uri", open_uri)
    icon = Mock(spec=TrashIcon)
    icon.open_trash.side_effect = lambda: TrashIcon.open_trash(icon)
    bar = Mock()
    bar._icon_at.return_value = icon
    event = Mock()
    event.button.return_value = Qt.MouseButton.LeftButton
    DockBarMouseEvents.mouseReleaseEvent(bar, event)
    open_uri.assert_called_once_with(URI)


def test_dolphin_default_opens_new_window(monkeypatch):
    monkeypatch.setattr(
        file_manager, "_default_fm_id", lambda: "org.kde.dolphin.desktop"
    )
    monkeypatch.setattr(file_manager.shutil, "which", lambda name: "/usr/bin/dolphin")
    gio = Mock(return_value=True)
    monkeypatch.setattr(file_manager, "_open_with_gio_handler", gio)
    popen = Mock()
    monkeypatch.setattr(file_manager.subprocess, "Popen", popen)
    monkeypatch.setenv(ENV, "layer-shell")
    assert file_manager.open_uri(URI) is True
    assert popen.call_args[0][0] == ["dolphin", "--new-window", URI]
    assert ENV not in popen.call_args[1]["env"]
    gio.assert_not_called()


def test_trash_context_menu_event_does_not_show_menu(monkeypatch):
    icon = TrashIcon.__new__(TrashIcon)
    shown = Mock()
    icon._show_context_menu = shown
    event = Mock()
    TrashIcon.contextMenuEvent(icon, event)
    event.accept.assert_called_once()
    shown.assert_not_called()


def test_open_trash_uses_dolphin_trash_uri(monkeypatch):
    monkeypatch.setattr(
        file_manager, "_default_fm_id", lambda: "org.kde.dolphin.desktop"
    )
    monkeypatch.setattr(file_manager.shutil, "which", lambda name: "/usr/bin/dolphin")
    popen = Mock()
    monkeypatch.setattr(file_manager.subprocess, "Popen", popen)
    assert file_manager.open_trash() is True
    assert popen.call_args[0][0] == ["dolphin", "--new-window", "trash:/"]
