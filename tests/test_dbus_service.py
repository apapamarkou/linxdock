"""Integration-style tests for the QtDBus D-Bus adapter (task 2.2.16).

Verifies:
- DockDBusAdapter is importable and is a QDBusAbstractAdaptor subclass
- All expected D-Bus methods exist and are callable
- Service name and object path constants have the correct values
- Introspection XML contains all expected methods
"""

from unittest.mock import MagicMock

import pytest
from PyQt6.QtCore import QObject
from PyQt6.QtDBus import QDBusAbstractAdaptor

# ---------------------------------------------------------------------------
# Module-level imports (real PyQt6 — no stubs needed, QtDBus is available)
# ---------------------------------------------------------------------------
from linxdock.dbus_adapter import (
    DBUS_INTERFACE,
    DBUS_OBJECT_PATH,
    DBUS_SERVICE_NAME,
    DockDBusAdapter,
)

# ---------------------------------------------------------------------------
# Shared fixture: QApplication is required for QObject creation
# ---------------------------------------------------------------------------


@pytest.fixture
def dock_bar():
    return MagicMock()


@pytest.fixture
def adapter(qapp, dock_bar):
    """Create a DockDBusAdapter backed by a minimal QObject parent."""
    parent = QObject()
    return DockDBusAdapter(parent, dock_bar)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------


class TestConstants:
    def test_service_name(self):
        assert DBUS_SERVICE_NAME == "io.github.linxdock"

    def test_object_path(self):
        assert DBUS_OBJECT_PATH == "/io/github/linxdock"

    def test_interface_name(self):
        assert DBUS_INTERFACE == "io.github.linxdock.Dock1"


# ---------------------------------------------------------------------------
# Class structure
# ---------------------------------------------------------------------------


class TestAdapterClass:
    def test_is_qdbusabstractadaptor_subclass(self):
        assert issubclass(DockDBusAdapter, QDBusAbstractAdaptor)

    def test_instantiates_without_error(self, adapter):
        assert adapter is not None


# ---------------------------------------------------------------------------
# Method existence
# ---------------------------------------------------------------------------

EXPECTED_METHODS = [
    "PinApp",
    "UnpinApp",
    "GetPinnedApps",
    "SetBadge",
    "SetProgress",
    "BounceApp",
    "UpdateRunningApps",
    "Quit",
]


class TestMethodExistence:
    @pytest.mark.parametrize("method_name", EXPECTED_METHODS)
    def test_method_exists(self, adapter, method_name):
        assert hasattr(adapter, method_name), f"Missing method: {method_name}"
        assert callable(getattr(adapter, method_name)), f"Not callable: {method_name}"


# ---------------------------------------------------------------------------
# Basic call smoke tests
# ---------------------------------------------------------------------------


class TestMethodCallable:
    def test_pin_app_returns_bool(self, adapter):
        result = adapter.PinApp("/usr/share/applications/test.desktop")
        assert isinstance(result, bool)

    def test_unpin_app_returns_bool(self, adapter):
        result = adapter.UnpinApp("/usr/share/applications/test.desktop")
        assert isinstance(result, bool)

    def test_get_pinned_apps_returns_list(self, adapter, dock_bar):
        dock_bar.config.pinned_apps = []
        result = adapter.GetPinnedApps()
        assert isinstance(result, list)

    def test_set_badge_does_not_raise(self, adapter):
        adapter.SetBadge("/usr/share/applications/test.desktop", 3)

    def test_set_progress_does_not_raise(self, adapter):
        adapter.SetProgress("/usr/share/applications/test.desktop", 0.5)

    def test_bounce_app_does_not_raise(self, adapter):
        adapter.BounceApp("/usr/share/applications/test.desktop")

    def test_update_running_apps_does_not_raise(self, adapter):
        from PyQt6.QtDBus import QDBusMessage

        # Build a minimal no-op method call message
        message = QDBusMessage.createMethodCall(
            "io.github.linxdock",
            "/io/github/linxdock",
            "io.github.linxdock.Dock1",
            "UpdateRunningApps",
        )
        adapter.UpdateRunningApps(message)

    def test_quit_does_not_raise_outside_event_loop(self, adapter, monkeypatch):
        """Quit() should not raise even when no event loop is running."""
        from PyQt6.QtWidgets import QApplication

        monkeypatch.setattr(QApplication, "quit", lambda: None)
        adapter.Quit()


# ---------------------------------------------------------------------------
# Introspection XML
# ---------------------------------------------------------------------------


class TestIntrospectionXML:
    def test_xml_contains_all_methods(self):
        xml = DockDBusAdapter._INTROSPECTION_XML
        for method in EXPECTED_METHODS:
            assert method in xml, f"Method {method!r} missing from introspection XML"

    def test_xml_contains_interface_name(self):
        xml = DockDBusAdapter._INTROSPECTION_XML
        assert "io.github.linxdock.Dock1" in xml
