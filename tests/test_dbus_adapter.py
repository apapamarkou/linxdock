"""Unit tests for DockDBusAdapter — task 2.2.3 (PinApp)."""

from unittest.mock import MagicMock

import pytest
from PyQt6.QtCore import QObject

from linxdock.dbus_adapter import (
    DBUS_INTERFACE,
    DBUS_OBJECT_PATH,
    DBUS_SERVICE_NAME,
    DockDBusAdapter,
)

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def dock_bar():
    return MagicMock()


@pytest.fixture
def adapter(qapp, dock_bar):
    parent = QObject()
    return DockDBusAdapter(parent, dock_bar)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestGetPinnedApps:
    def test_returns_pinned_apps_list(self, adapter, dock_bar):
        dock_bar.config.pinned_apps = [
            "/usr/share/applications/a.desktop",
            "/usr/share/applications/b.desktop",
        ]
        result = adapter.GetPinnedApps()
        assert result == [
            "/usr/share/applications/a.desktop",
            "/usr/share/applications/b.desktop",
        ]

    def test_returns_empty_list_when_no_pinned_apps(self, adapter, dock_bar):
        dock_bar.config.pinned_apps = []
        result = adapter.GetPinnedApps()
        assert result == []

    def test_returns_copy_not_original(self, adapter, dock_bar):
        original = ["/usr/share/applications/a.desktop"]
        dock_bar.config.pinned_apps = original
        result = adapter.GetPinnedApps()
        result.append("/extra.desktop")
        assert dock_bar.config.pinned_apps == original

    def test_exception_returns_empty_list(self, adapter, dock_bar):
        type(dock_bar.config).pinned_apps = property(
            lambda self: (_ for _ in ()).throw(RuntimeError("broken"))
        )
        result = adapter.GetPinnedApps()
        assert result == []


class TestPinApp:
    def test_success_returns_ok(self, adapter, dock_bar, tmp_path):
        p = tmp_path / "app.desktop"
        p.write_text("[Desktop Entry]\nName=Test\n")
        result = adapter.PinApp(str(p))
        assert result == "ok"
        dock_bar.pin_app.assert_called_once_with(str(p))

    def test_exception_returns_error_response(self, adapter, dock_bar, tmp_path):
        dock_bar.pin_app.side_effect = RuntimeError("boom")
        p = tmp_path / "app.desktop"
        p.write_text("")
        result = adapter.PinApp(str(p))
        assert result.startswith("error:")

    def test_empty_path_returns_error_response(self, adapter, dock_bar):
        result = adapter.PinApp("")
        assert result.startswith("error: invalid desktop_path")
        dock_bar.pin_app.assert_not_called()


# ---------------------------------------------------------------------------
# Quit authentication (task 2.4.10)
# ---------------------------------------------------------------------------


def _make_quit_message(token=None):
    from PyQt6.QtDBus import QDBusMessage

    message = QDBusMessage.createMethodCall(
        DBUS_SERVICE_NAME,
        DBUS_OBJECT_PATH,
        DBUS_INTERFACE,
        "Quit",
    )
    if token is not None:
        message.setArguments([token])
    return message


class TestQuitAuthentication:
    def test_authorized_same_uid_returns_ok_and_quits(self, adapter, monkeypatch):
        import os

        from PyQt6.QtWidgets import QApplication

        monkeypatch.setattr(QApplication, "quit", lambda: None)
        monkeypatch.setattr(
            "linxdock.dbus_adapter._resolve_caller_uid",
            lambda message: os.getuid(),
        )
        result = adapter.Quit(_make_quit_message())
        assert result == "ok"

    def test_unauthorized_different_uid_rejected(self, adapter, monkeypatch):
        from PyQt6.QtWidgets import QApplication

        quit_mock = MagicMock()
        monkeypatch.setattr(QApplication, "quit", quit_mock)
        monkeypatch.setattr(
            "linxdock.dbus_adapter._resolve_caller_uid",
            lambda message: 99999,
        )
        result = adapter.Quit(_make_quit_message())
        assert result.startswith("error: unauthorized Quit")
        quit_mock.assert_not_called()

    def test_token_match_authorizes_when_uid_unavailable(self, adapter, monkeypatch):
        from PyQt6.QtWidgets import QApplication

        quit_mock = MagicMock()
        monkeypatch.setattr(QApplication, "quit", quit_mock)
        monkeypatch.setattr(
            "linxdock.dbus_adapter._resolve_caller_uid",
            lambda message: None,
        )
        monkeypatch.setenv("LINXDOCK_QUIT_TOKEN", "secret-token")
        result = adapter.Quit(_make_quit_message("secret-token"))
        assert result == "ok"
        quit_mock.assert_called_once()

    def test_token_mismatch_rejected(self, adapter, monkeypatch):
        from PyQt6.QtWidgets import QApplication

        quit_mock = MagicMock()
        monkeypatch.setattr(QApplication, "quit", quit_mock)
        monkeypatch.setattr(
            "linxdock.dbus_adapter._resolve_caller_uid",
            lambda message: None,
        )
        monkeypatch.setenv("LINXDOCK_QUIT_TOKEN", "secret-token")
        result = adapter.Quit(_make_quit_message("wrong-token"))
        assert result.startswith("error: unauthorized Quit")
        quit_mock.assert_not_called()

    def test_no_uid_no_token_config_rejected(self, adapter, monkeypatch):
        from PyQt6.QtWidgets import QApplication

        quit_mock = MagicMock()
        monkeypatch.setattr(QApplication, "quit", quit_mock)
        monkeypatch.setattr(
            "linxdock.dbus_adapter._resolve_caller_uid",
            lambda message: None,
        )
        monkeypatch.delenv("LINXDOCK_QUIT_TOKEN", raising=False)
        result = adapter.Quit(_make_quit_message())
        assert result.startswith("error: unauthorized Quit")
        quit_mock.assert_not_called()

    def test_unauthorized_call_logs_warning(self, adapter, monkeypatch, caplog):
        import logging

        monkeypatch.setattr(
            "linxdock.dbus_adapter._resolve_caller_uid",
            lambda message: 99999,
        )
        with caplog.at_level(logging.WARNING, logger="linxdock.dbus_adapter"):
            result = adapter.Quit(_make_quit_message())
        assert result.startswith("error: unauthorized Quit")
        assert any("Quit" in r.message for r in caplog.records)
