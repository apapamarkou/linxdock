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
from PyQt6.QtDBus import QDBusAbstractAdaptor, QDBusMessage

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
    def test_pin_app_returns_response_string(self, adapter):
        result = adapter.PinApp("/usr/share/applications/test.desktop")
        assert isinstance(result, str)

    def test_unpin_app_returns_response_string(self, adapter):
        result = adapter.UnpinApp("/usr/share/applications/test.desktop")
        assert isinstance(result, str)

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
        import os

        from PyQt6.QtWidgets import QApplication

        monkeypatch.setattr(QApplication, "quit", lambda: None)
        monkeypatch.setattr(
            "linxdock.dbus_adapter._resolve_caller_uid",
            lambda message: os.getuid(),
        )
        message = QDBusMessage.createMethodCall(
            DBUS_SERVICE_NAME,
            DBUS_OBJECT_PATH,
            DBUS_INTERFACE,
            "Quit",
        )
        response = adapter.Quit(message)
        assert response == "ok"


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


# ---------------------------------------------------------------------------
# Task 2.4.1: PinApp desktop_path validation
# ---------------------------------------------------------------------------


class TestPinAppValidation:
    def test_empty_string_returns_error(self, adapter):
        assert adapter.PinApp("").startswith("error:")

    def test_whitespace_only_returns_error(self, adapter):
        assert adapter.PinApp("   ").startswith("error:")

    def test_missing_desktop_extension_returns_error(self, adapter, tmp_path):
        p = tmp_path / "app.txt"
        p.write_text("")
        assert adapter.PinApp(str(p)).startswith("error:")

    def test_nonexistent_file_returns_error(self, adapter):
        assert adapter.PinApp("/nonexistent/path/app.desktop").startswith("error:")

    def test_valid_desktop_file_returns_ok(self, adapter, tmp_path, dock_bar):
        p = tmp_path / "app.desktop"
        p.write_text("[Desktop Entry]\nName=Test\n")
        result = adapter.PinApp(str(p))
        assert result == "ok"
        dock_bar.pin_app.assert_called_once_with(str(p))

    def test_warning_logged_for_empty_path(self, adapter, caplog):
        import logging

        with caplog.at_level(logging.WARNING):
            adapter.PinApp("")
        assert any("non-empty string" in r.message for r in caplog.records)

    def test_warning_logged_for_missing_extension(self, adapter, tmp_path, caplog):
        import logging

        p = tmp_path / "app.txt"
        p.write_text("")
        with caplog.at_level(logging.WARNING):
            adapter.PinApp(str(p))
        assert any(".desktop" in r.message for r in caplog.records)

    def test_warning_logged_for_nonexistent_file(self, adapter, caplog):
        import logging

        with caplog.at_level(logging.WARNING):
            adapter.PinApp("/nonexistent/app.desktop")
        assert any("does not exist" in r.message for r in caplog.records)


# ---------------------------------------------------------------------------
# Task 2.4.2: UnpinApp desktop_path validation
# ---------------------------------------------------------------------------


class TestUnpinAppValidation:
    def test_empty_string_returns_error(self, adapter):
        assert adapter.UnpinApp("").startswith("error:")

    def test_whitespace_only_returns_error(self, adapter):
        assert adapter.UnpinApp("   ").startswith("error:")

    def test_missing_desktop_extension_returns_error(self, adapter, tmp_path):
        p = tmp_path / "app.txt"
        p.write_text("")
        assert adapter.UnpinApp(str(p)).startswith("error:")

    def test_nonexistent_file_returns_error(self, adapter):
        assert adapter.UnpinApp("/nonexistent/path/app.desktop").startswith("error:")

    def test_valid_desktop_file_returns_ok(self, adapter, tmp_path, dock_bar):
        p = tmp_path / "app.desktop"
        p.write_text("[Desktop Entry]\nName=Test\n")
        result = adapter.UnpinApp(str(p))
        assert result == "ok"
        dock_bar.unpin_app.assert_called_once_with(str(p))

    def test_warning_logged_for_empty_path(self, adapter, caplog):
        import logging

        with caplog.at_level(logging.WARNING):
            adapter.UnpinApp("")
        assert any("non-empty string" in r.message for r in caplog.records)

    def test_warning_logged_for_missing_extension(self, adapter, tmp_path, caplog):
        import logging

        p = tmp_path / "app.txt"
        p.write_text("")
        with caplog.at_level(logging.WARNING):
            adapter.UnpinApp(str(p))
        assert any(".desktop" in r.message for r in caplog.records)

    def test_warning_logged_for_nonexistent_file(self, adapter, caplog):
        import logging

        with caplog.at_level(logging.WARNING):
            adapter.UnpinApp("/nonexistent/app.desktop")
        assert any("does not exist" in r.message for r in caplog.records)


# ---------------------------------------------------------------------------
# Task 2.4.3: SetBadge desktop_path validation
# ---------------------------------------------------------------------------


class TestSetBadgeValidation:
    def test_empty_string_returns_error(self, adapter):
        assert adapter.SetBadge("", 3).startswith("error:")

    def test_whitespace_only_returns_error(self, adapter):
        assert adapter.SetBadge("   ", 1).startswith("error:")

    def test_missing_desktop_extension_returns_error(self, adapter, tmp_path):
        p = tmp_path / "app.txt"
        p.write_text("")
        assert adapter.SetBadge(str(p), 2).startswith("error:")

    def test_nonexistent_file_returns_error(self, adapter):
        assert adapter.SetBadge("/nonexistent/path/app.desktop", 5).startswith("error:")

    def test_warning_logged_for_empty_path(self, adapter, caplog):
        import logging

        with caplog.at_level(logging.WARNING):
            adapter.SetBadge("", 1)
        assert any("non-empty string" in r.message for r in caplog.records)

    def test_warning_logged_for_missing_extension(self, adapter, tmp_path, caplog):
        import logging

        p = tmp_path / "app.txt"
        p.write_text("")
        with caplog.at_level(logging.WARNING):
            adapter.SetBadge(str(p), 1)
        assert any(".desktop" in r.message for r in caplog.records)

    def test_warning_logged_for_nonexistent_file(self, adapter, caplog):
        import logging

        with caplog.at_level(logging.WARNING):
            adapter.SetBadge("/nonexistent/app.desktop", 1)
        assert any("does not exist" in r.message for r in caplog.records)


# ---------------------------------------------------------------------------
# Task 2.4.6: SetBadge badge count range validation (0-999)
# ---------------------------------------------------------------------------
class TestSetBadgeCountValidation:
    @pytest.fixture
    def valid_path(self, tmp_path):
        p = tmp_path / "app.desktop"
        p.write_text("")
        return str(p)

    def test_negative_count_rejected(self, adapter, dock_bar, valid_path, caplog):
        import logging

        with caplog.at_level(logging.WARNING):
            adapter.SetBadge(valid_path, -1)
        assert any("0-999" in r.message for r in caplog.records)
        dock_bar.handle_set_badge.assert_not_called()

    def test_count_above_999_rejected(self, adapter, dock_bar, valid_path, caplog):
        import logging

        with caplog.at_level(logging.WARNING):
            adapter.SetBadge(valid_path, 1000)
        assert any("0-999" in r.message for r in caplog.records)
        dock_bar.handle_set_badge.assert_not_called()

    def test_count_0_accepted(self, adapter, dock_bar, valid_path):
        adapter.SetBadge(valid_path, 0)
        dock_bar.handle_set_badge.assert_called_once_with(valid_path, 0)

    def test_count_999_accepted(self, adapter, dock_bar, valid_path):
        adapter.SetBadge(valid_path, 999)
        dock_bar.handle_set_badge.assert_called_once_with(valid_path, 999)

    def test_non_integer_count_rejected(self, adapter, dock_bar, valid_path, caplog):
        import logging

        with caplog.at_level(logging.WARNING):
            adapter.SetBadge(valid_path, 3.5)
        assert any("must be an integer" in r.message for r in caplog.records)
        dock_bar.handle_set_badge.assert_not_called()

    def test_bool_count_rejected(self, adapter, dock_bar, valid_path, caplog):
        import logging

        with caplog.at_level(logging.WARNING):
            adapter.SetBadge(valid_path, True)
        assert any("must be an integer" in r.message for r in caplog.records)
        dock_bar.handle_set_badge.assert_not_called()


# ---------------------------------------------------------------------------
# Task 2.4.4: SetProgress desktop_path validation
# ---------------------------------------------------------------------------


class TestSetProgressValidation:
    def test_empty_string_returns_error(self, adapter):
        assert adapter.SetProgress("", 0.5).startswith("error:")

    def test_whitespace_only_returns_error(self, adapter):
        assert adapter.SetProgress("   ", 0.5).startswith("error:")

    def test_missing_desktop_extension_returns_error(self, adapter, tmp_path):
        p = tmp_path / "app.txt"
        p.write_text("")
        assert adapter.SetProgress(str(p), 0.5).startswith("error:")

    def test_nonexistent_file_returns_error(self, adapter):
        assert adapter.SetProgress("/nonexistent/path/app.desktop", 0.5).startswith(
            "error:"
        )

    def test_warning_logged_for_empty_path(self, adapter, caplog):
        import logging

        with caplog.at_level(logging.WARNING):
            adapter.SetProgress("", 0.5)
        assert any("non-empty string" in r.message for r in caplog.records)

    def test_warning_logged_for_missing_extension(self, adapter, tmp_path, caplog):
        import logging

        p = tmp_path / "app.txt"
        p.write_text("")
        with caplog.at_level(logging.WARNING):
            adapter.SetProgress(str(p), 0.5)
        assert any(".desktop" in r.message for r in caplog.records)

    def test_warning_logged_for_nonexistent_file(self, adapter, caplog):
        import logging

        with caplog.at_level(logging.WARNING):
            adapter.SetProgress("/nonexistent/app.desktop", 0.5)
        assert any("does not exist" in r.message for r in caplog.records)


# ---------------------------------------------------------------------------
# Task 2.4.5: BounceApp desktop_path validation
# ---------------------------------------------------------------------------


class TestBounceAppValidation:
    def test_empty_string_returns_error(self, adapter):
        assert adapter.BounceApp("").startswith("error:")

    def test_whitespace_only_returns_error(self, adapter):
        assert adapter.BounceApp("   ").startswith("error:")

    def test_missing_desktop_extension_returns_error(self, adapter, tmp_path):
        p = tmp_path / "app.txt"
        p.write_text("")
        assert adapter.BounceApp(str(p)).startswith("error:")

    def test_nonexistent_file_returns_error(self, adapter):
        assert adapter.BounceApp("/nonexistent/path/app.desktop").startswith("error:")

    def test_warning_logged_for_empty_path(self, adapter, caplog):
        import logging

        with caplog.at_level(logging.WARNING):
            adapter.BounceApp("")
        assert any("non-empty string" in r.message for r in caplog.records)

    def test_warning_logged_for_missing_extension(self, adapter, tmp_path, caplog):
        import logging

        p = tmp_path / "app.txt"
        p.write_text("")
        with caplog.at_level(logging.WARNING):
            adapter.BounceApp(str(p))
        assert any(".desktop" in r.message for r in caplog.records)

    def test_warning_logged_for_nonexistent_file(self, adapter, caplog):
        import logging

        with caplog.at_level(logging.WARNING):
            adapter.BounceApp("/nonexistent/app.desktop")
        assert any("does not exist" in r.message for r in caplog.records)


# ---------------------------------------------------------------------------
# Task 2.4.7: SetProgress progress range validation (0.0-1.0 or -1)
# ---------------------------------------------------------------------------
class TestSetProgressRangeValidation:
    @pytest.fixture
    def valid_path(self, tmp_path):
        p = tmp_path / "app.desktop"
        p.write_text("")
        return str(p)

    def test_negative_below_minus1_rejected(
        self, adapter, dock_bar, valid_path, caplog
    ):
        import logging

        with caplog.at_level(logging.WARNING):
            adapter.SetProgress(valid_path, -0.5)
        assert any("0.0-1.0" in r.message for r in caplog.records)
        dock_bar.handle_set_progress.assert_not_called()

    def test_above_1_rejected(self, adapter, dock_bar, valid_path, caplog):
        import logging

        with caplog.at_level(logging.WARNING):
            adapter.SetProgress(valid_path, 1.5)
        assert any("0.0-1.0" in r.message for r in caplog.records)
        dock_bar.handle_set_progress.assert_not_called()

    def test_minus1_clear_sentinel_accepted(self, adapter, dock_bar, valid_path):
        adapter.SetProgress(valid_path, -1.0)
        dock_bar.handle_set_progress.assert_called_once_with(valid_path, -1.0)

    def test_minus1_int_sentinel_accepted(self, adapter, dock_bar, valid_path):
        adapter.SetProgress(valid_path, -1)
        dock_bar.handle_set_progress.assert_called_once_with(valid_path, -1)

    def test_0_accepted(self, adapter, dock_bar, valid_path):
        adapter.SetProgress(valid_path, 0.0)
        dock_bar.handle_set_progress.assert_called_once_with(valid_path, 0.0)

    def test_1_accepted(self, adapter, dock_bar, valid_path):
        adapter.SetProgress(valid_path, 1.0)
        dock_bar.handle_set_progress.assert_called_once_with(valid_path, 1.0)

    def test_non_numeric_rejected(self, adapter, dock_bar, valid_path, caplog):
        import logging

        with caplog.at_level(logging.WARNING):
            adapter.SetProgress(valid_path, "0.5")
        assert any("must be a number" in r.message for r in caplog.records)
        dock_bar.handle_set_progress.assert_not_called()

    def test_bool_rejected(self, adapter, dock_bar, valid_path, caplog):
        import logging

        with caplog.at_level(logging.WARNING):
            adapter.SetProgress(valid_path, True)
        assert any("must be a number" in r.message for r in caplog.records)
        dock_bar.handle_set_progress.assert_not_called()


# ---------------------------------------------------------------------------
# Task 2.4.8: structured error responses for invalid inputs
# ---------------------------------------------------------------------------
class TestErrorResponses:
    """Every validated method returns "ok" or "error: <reason>"."""

    @pytest.fixture
    def valid_path(self, tmp_path):
        p = tmp_path / "app.desktop"
        p.write_text("")
        return str(p)

    def test_pin_app_error_includes_reason(self, adapter):
        result = adapter.PinApp("")
        assert result.startswith("error: invalid desktop_path")

    def test_unpin_app_error_includes_reason(self, adapter):
        result = adapter.UnpinApp("/nonexistent/app.desktop")
        assert result.startswith("error: invalid desktop_path")
        assert "does not exist" in result

    def test_set_badge_error_includes_reason(self, adapter, valid_path):
        result = adapter.SetBadge(valid_path, 1000)
        assert result.startswith("error: invalid count")
        assert "0-999" in result

    def test_set_progress_error_includes_reason(self, adapter, valid_path):
        result = adapter.SetProgress(valid_path, 2.0)
        assert result.startswith("error: invalid progress")
        assert "0.0-1.0" in result

    def test_bounce_app_error_includes_reason(self, adapter):
        result = adapter.BounceApp("foo.txt")
        assert result.startswith("error: invalid desktop_path")

    def test_valid_calls_return_ok(self, adapter, dock_bar, valid_path):
        assert adapter.PinApp(valid_path) == "ok"
        assert adapter.UnpinApp(valid_path) == "ok"
        assert adapter.SetBadge(valid_path, 5) == "ok"
        assert adapter.SetProgress(valid_path, 0.5) == "ok"
        assert adapter.BounceApp(valid_path) == "ok"
        dock_bar.pin_app.assert_called_once()
        dock_bar.unpin_app.assert_called_once()
        dock_bar.handle_set_badge.assert_called_once()
        dock_bar.handle_set_progress.assert_called_once()
        dock_bar.handle_bounce_app.assert_called_once()

    def test_error_response_logged_as_warning(self, adapter, caplog):
        import logging

        with caplog.at_level(logging.WARNING):
            adapter.SetBadge("", 1)
        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert any("validation failure" in r.getMessage() for r in warnings)
        # Log must name the method and the invalid input.
        record = warnings[0].getMessage()
        assert "SetBadge" in record and "''" in record

    def test_dock_bar_exception_returns_error_response(
        self, adapter, dock_bar, valid_path
    ):
        dock_bar.handle_set_badge.side_effect = RuntimeError("boom")
        result = adapter.SetBadge(valid_path, 3)
        assert result.startswith("error: set badge failed")

    def test_error_responses_never_raise(self, adapter):
        # Invalid inputs must produce structured errors, not exceptions.
        adapter.PinApp(None)  # type: ignore[arg-type]
        adapter.SetBadge("", -5)
        adapter.SetProgress("x", "bad")  # type: ignore[arg-type]
        adapter.BounceApp("")

    def test_badge_and_progress_path_checked_before_value(
        self, adapter, dock_bar, valid_path
    ):
        # An invalid path takes precedence over an invalid count.
        result = adapter.SetBadge("/nonexistent/app.desktop", 1000)
        assert result.startswith("error: invalid desktop_path")
        dock_bar.handle_set_badge.assert_not_called()
