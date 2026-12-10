"""Comprehensive unit tests for D-Bus input validation (task 2.4.11).

Covers ALL validation cases for the QtDBus adapter's validated methods:
- Valid desktop_path passes validation for every method
- Non-existent / non-string / malformed desktop_path rejected
- Badge count range (0-999) and type validation
- Progress range (0.0-1.0 or -1 sentinel) and type validation
- Structured "error: <reason>" responses for every rejection
- Validation failures are logged as warnings
"""

import logging
from typing import ClassVar
from unittest.mock import MagicMock

import pytest
from PyQt6.QtCore import QObject

from linxdock.dbus_adapter import DockDBusAdapter

METHODS = ["PinApp", "UnpinApp", "SetBadge", "SetProgress", "BounceApp"]


@pytest.fixture
def dock_bar():
    return MagicMock()


@pytest.fixture
def adapter(qapp, dock_bar):
    parent = QObject()
    return DockDBusAdapter(parent, dock_bar)


@pytest.fixture
def valid_path(tmp_path):
    p = tmp_path / "app.desktop"
    p.write_text("[Desktop Entry]\nName=Test\n")
    return str(p)


def make_call(adapter, method, path, value=None):
    """Invoke a validated adapter method with an optional second argument."""
    if method in ("SetBadge", "SetProgress"):
        return getattr(adapter, method)(path, value)
    return getattr(adapter, method)(path)


# ---------------------------------------------------------------------------
# 1. Valid desktop_path passes validation for every method
# ---------------------------------------------------------------------------


class TestValidPathPasses:
    def test_pin_app_ok(self, adapter, dock_bar, valid_path):
        assert adapter.PinApp(valid_path) == "ok"
        dock_bar.pin_app.assert_called_once_with(valid_path)

    def test_unpin_app_ok(self, adapter, dock_bar, valid_path):
        assert adapter.UnpinApp(valid_path) == "ok"
        dock_bar.unpin_app.assert_called_once_with(valid_path)

    def test_set_badge_ok(self, adapter, dock_bar, valid_path):
        assert adapter.SetBadge(valid_path, 7) == "ok"
        dock_bar.handle_set_badge.assert_called_once_with(valid_path, 7)

    def test_set_progress_ok(self, adapter, dock_bar, valid_path):
        assert adapter.SetProgress(valid_path, 0.5) == "ok"
        dock_bar.handle_set_progress.assert_called_once_with(valid_path, 0.5)

    def test_bounce_app_ok(self, adapter, dock_bar, valid_path):
        assert adapter.BounceApp(valid_path) == "ok"
        dock_bar.handle_bounce_app.assert_called_once_with(valid_path)


# ---------------------------------------------------------------------------
# 2. Non-existent desktop_path rejected for every method
# ---------------------------------------------------------------------------


class TestNonExistentPathRejected:
    NONEXISTENT = "/nonexistent/path/app.desktop"

    @pytest.mark.parametrize("method", METHODS)
    def test_returns_error_response(self, adapter, method):
        result = make_call(
            adapter, method, self.NONEXISTENT, 3 if method == "SetBadge" else 0.5
        )
        assert result.startswith("error: invalid desktop_path")
        assert "does not exist" in result

    @pytest.mark.parametrize("method", ["PinApp", "UnpinApp", "BounceApp"])
    def test_dock_bar_not_called(self, adapter, dock_bar, method):
        make_call(adapter, method, self.NONEXISTENT)
        assert not dock_bar.method_calls

    @pytest.mark.parametrize("method", METHODS)
    def test_logged_as_warning(self, adapter, method, caplog):
        with caplog.at_level(logging.WARNING):
            make_call(
                adapter, method, self.NONEXISTENT, 3 if method == "SetBadge" else 0.5
            )
        assert any(
            r.levelno == logging.WARNING
            and "does not exist" in r.getMessage()
            and method in r.getMessage()
            for r in caplog.records
        )


# ---------------------------------------------------------------------------
# 3. Non-string desktop_path rejected for every method
# ---------------------------------------------------------------------------


class TestNonStringPathRejected:
    BAD_PATHS: ClassVar[list] = [None, 42, 3.14, ["/x/y.desktop"], {"k": 1}]

    @pytest.mark.parametrize("method", METHODS)
    @pytest.mark.parametrize("bad_path", BAD_PATHS)
    def test_returns_error_response(self, adapter, dock_bar, method, bad_path):
        result = make_call(
            adapter, method, bad_path, 3 if method == "SetBadge" else 0.5
        )
        assert result.startswith("error: invalid desktop_path")
        assert "non-empty string" in result
        assert not dock_bar.method_calls

    @pytest.mark.parametrize("method", METHODS)
    def test_none_path_logged_as_warning(self, adapter, method, caplog):
        with caplog.at_level(logging.WARNING):
            make_call(adapter, method, None, 3 if method == "SetBadge" else 0.5)
        assert any(
            "must be a non-empty string" in r.getMessage()
            for r in caplog.records
            if r.levelno == logging.WARNING
        )


# ---------------------------------------------------------------------------
# 3b. desktop_path pointing to a directory rejected for every method
# ---------------------------------------------------------------------------


class TestDirectoryPathRejected:
    @pytest.mark.parametrize("method", METHODS)
    def test_directory_path_returns_error(self, adapter, dock_bar, tmp_path, method):
        (tmp_path / "app.desktop").mkdir()  # directory, not a file
        dir_path = str(tmp_path / "app.desktop")
        result = make_call(
            adapter, method, dir_path, 3 if method == "SetBadge" else 0.5
        )
        assert result.startswith("error: invalid desktop_path")
        assert "does not exist" in result
        assert not dock_bar.method_calls

    @pytest.mark.parametrize("method", METHODS)
    def test_directory_path_logged_as_warning(self, adapter, tmp_path, method, caplog):
        (tmp_path / "app.desktop").mkdir()
        with caplog.at_level(logging.WARNING):
            make_call(
                adapter,
                method,
                str(tmp_path / "app.desktop"),
                3 if method == "SetBadge" else 0.5,
            )
        assert any(
            r.levelno == logging.WARNING and "does not exist" in r.getMessage()
            for r in caplog.records
        )


# ---------------------------------------------------------------------------
# 4. Badge count out of range rejected with error response
# ---------------------------------------------------------------------------


class TestBadgeOutOfRange:
    @pytest.mark.parametrize("count", [-1, -100, 1000, 5000])
    def test_returns_error_response(self, adapter, dock_bar, valid_path, count):
        result = adapter.SetBadge(valid_path, count)
        assert result.startswith("error: invalid count")
        assert "0-999" in result
        dock_bar.handle_set_badge.assert_not_called()

    @pytest.mark.parametrize("count", [0, 1, 500, 999])
    def test_in_range_accepted(self, adapter, dock_bar, valid_path, count):
        assert adapter.SetBadge(valid_path, count) == "ok"
        dock_bar.handle_set_badge.assert_called_once_with(valid_path, count)

    @pytest.mark.parametrize("count", [-1, 1000])
    def test_logged_as_warning(self, adapter, valid_path, caplog, count):
        with caplog.at_level(logging.WARNING):
            adapter.SetBadge(valid_path, count)
        assert any(
            "0-999" in r.getMessage()
            for r in caplog.records
            if r.levelno == logging.WARNING
        )


# ---------------------------------------------------------------------------
# 5. Non-integer badge count rejected
# ---------------------------------------------------------------------------


class TestBadgeNonInteger:
    @pytest.mark.parametrize("count", [3.5, 3.0, "5", None, [3], True, False])
    def test_returns_error_response(self, adapter, dock_bar, valid_path, count):
        result = adapter.SetBadge(valid_path, count)
        assert result.startswith("error: invalid count")
        assert "must be an integer" in result
        dock_bar.handle_set_badge.assert_not_called()

    def test_logged_as_warning(self, adapter, valid_path, caplog):
        with caplog.at_level(logging.WARNING):
            adapter.SetBadge(valid_path, 3.5)
        assert any(
            "must be an integer" in r.getMessage()
            for r in caplog.records
            if r.levelno == logging.WARNING
        )


# ---------------------------------------------------------------------------
# 6. Progress out of range rejected with error response
# ---------------------------------------------------------------------------


class TestProgressOutOfRange:
    @pytest.mark.parametrize("progress", [-0.5, -2.0, 1.0001, 1.5, 2.0])
    def test_returns_error_response(self, adapter, dock_bar, valid_path, progress):
        result = adapter.SetProgress(valid_path, progress)
        assert result.startswith("error: invalid progress")
        assert "0.0-1.0" in result
        dock_bar.handle_set_progress.assert_not_called()

    @pytest.mark.parametrize("progress", [-1, -1.0, 0.0, 0.25, 1.0])
    def test_in_range_or_sentinel_accepted(
        self, adapter, dock_bar, valid_path, progress
    ):
        assert adapter.SetProgress(valid_path, progress) == "ok"
        dock_bar.handle_set_progress.assert_called_once_with(valid_path, progress)

    @pytest.mark.parametrize("progress", [-0.5, 1.5])
    def test_logged_as_warning(self, adapter, valid_path, caplog, progress):
        with caplog.at_level(logging.WARNING):
            adapter.SetProgress(valid_path, progress)
        assert any(
            "0.0-1.0" in r.getMessage()
            for r in caplog.records
            if r.levelno == logging.WARNING
        )


# ---------------------------------------------------------------------------
# 7. Non-numeric progress rejected
# ---------------------------------------------------------------------------


class TestProgressNonNumeric:
    @pytest.mark.parametrize("progress", ["0.5", None, [0.5], {"p": 1}, True, False])
    def test_returns_error_response(self, adapter, dock_bar, valid_path, progress):
        result = adapter.SetProgress(valid_path, progress)
        assert result.startswith("error: invalid progress")
        assert "must be a number" in result
        dock_bar.handle_set_progress.assert_not_called()

    def test_logged_as_warning(self, adapter, valid_path, caplog):
        with caplog.at_level(logging.WARNING):
            adapter.SetProgress(valid_path, "0.5")
        assert any(
            "must be a number" in r.getMessage()
            for r in caplog.records
            if r.levelno == logging.WARNING
        )


# ---------------------------------------------------------------------------
# 8. Error responses: every invalid input yields "error: <reason>",
#    and no invalid input ever reaches the dock bar.
# ---------------------------------------------------------------------------


class TestErrorResponsesComplete:
    INVALID_CALLS: ClassVar[list] = [
        ("PinApp", ("",)),
        ("PinApp", ("/no/x.desktop",)),
        ("UnpinApp", ("",)),
        ("UnpinApp", ("/no/x.desktop",)),
        ("SetBadge", ("", 3)),
        ("SetBadge", ("/no/x.desktop", 3)),
        ("SetBadge", ("", 1000)),
        ("SetProgress", ("", 0.5)),
        ("SetProgress", ("/no/x.desktop", 0.5)),
        ("BounceApp", ("",)),
        ("BounceApp", ("/no/x.desktop",)),
    ]

    @pytest.mark.parametrize("method,args", INVALID_CALLS)
    def test_error_response_format(self, adapter, dock_bar, method, args):
        result = getattr(adapter, method)(*args)
        assert isinstance(result, str)
        assert result.startswith("error:")
        assert not dock_bar.method_calls

    def test_valid_inputs_all_ok(self, adapter, dock_bar, valid_path):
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


# ---------------------------------------------------------------------------
# 9. Validation failures are logged
# ---------------------------------------------------------------------------


class TestValidationLogging:
    @pytest.mark.parametrize(
        "method,args,fragment",
        [
            ("PinApp", ("",), "non-empty string"),
            ("PinApp", ("/no/x.txt",), ".desktop"),
            ("PinApp", ("/no/x.desktop",), "does not exist"),
            ("UnpinApp", ("",), "non-empty string"),
            ("UnpinApp", ("/no/x.desktop",), "does not exist"),
            ("SetBadge", ("", 1), "non-empty string"),
            ("SetBadge", ("/no/x.desktop", 1), "does not exist"),
            ("SetProgress", ("", 0.5), "non-empty string"),
            ("SetProgress", ("/no/x.desktop", 0.5), "does not exist"),
            ("BounceApp", ("",), "non-empty string"),
            ("BounceApp", ("/no/x.desktop",), "does not exist"),
        ],
    )
    def test_warning_logged(self, adapter, caplog, method, args, fragment):
        with caplog.at_level(logging.WARNING):
            getattr(adapter, method)(*args)
        assert any(
            r.levelno == logging.WARNING
            and "validation failure" in r.getMessage()
            and method in r.getMessage()
            and fragment in r.getMessage()
            for r in caplog.records
        )
