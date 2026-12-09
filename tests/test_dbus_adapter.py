"""Unit tests for DockDBusAdapter — task 2.2.3 (PinApp)."""

from unittest.mock import MagicMock

import pytest
from PyQt6.QtCore import QObject

from linxdock.dbus_adapter import DockDBusAdapter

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
    def test_success_returns_true(self, adapter, dock_bar):
        result = adapter.PinApp("/usr/share/applications/foo.desktop")
        assert result is True
        dock_bar.pin_app.assert_called_once_with("/usr/share/applications/foo.desktop")

    def test_exception_returns_false(self, adapter, dock_bar):
        dock_bar.pin_app.side_effect = RuntimeError("boom")
        result = adapter.PinApp("/usr/share/applications/bad.desktop")
        assert result is False

    def test_empty_path_still_delegates(self, adapter, dock_bar):
        adapter.PinApp("")
        dock_bar.pin_app.assert_called_once_with("")
