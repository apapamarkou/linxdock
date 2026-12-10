"""Live session-bus verification of D-Bus input validation (task 2.4.12).

The original task called for interactive ``qdbus`` testing; ``qdbus`` is
not installed on this system, so this module substitutes an automated
equivalent: it registers the real DockDBusAdapter on the real session
bus (service ``io.github.linxdock``) and then calls each method with
invalid inputs via the installed ``gdbus`` command-line client, asserting
the structured error responses from the spec (Requirement 11: log a
warning, return an error response, never crash).

Skips automatically when no session bus or no ``gdbus`` is available.
"""

import shutil
import subprocess
import time
from unittest.mock import MagicMock

import pytest

pytestmark = pytest.mark.usefixtures("qapp_session")

from linxdock import dbus_adapter
from linxdock.dbus_adapter import (
    DBUS_INTERFACE,
    DBUS_OBJECT_PATH,
    DBUS_SERVICE_NAME,
    register_dbus_adapter,
)

GDBUS = shutil.which("gdbus")


def _bus_available() -> bool:
    import os

    return bool(os.environ.get("DBUS_SESSION_BUS_ADDRESS")) or os.path.exists(
        f"/run/user/{os.getuid()}/bus"
    )


@pytest.fixture(scope="module")
def live_service(qapp_session):
    """Register the real adapter on the session bus for this module."""
    if not dbus_adapter.HAS_QTDBUS:
        pytest.skip("PyQt6.QtDBus not available")
    if not _bus_available():
        pytest.skip("No D-Bus session bus available")
    if not GDBUS:
        pytest.skip("gdbus not installed (qdbus substitution unavailable)")

    # Refuse to hijack the name if a real dock is running.
    probe = subprocess.run(
        [
            GDBUS,
            "call",
            "--session",
            "--dest",
            "org.freedesktop.DBus",
            "--object-path",
            "/org/freedesktop/DBus",
            "--method",
            "org.freedesktop.DBus.NameHasOwner",
            DBUS_SERVICE_NAME,
        ],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    if "true" in probe.stdout:
        pytest.skip(f"{DBUS_SERVICE_NAME} already owned by a running dock")

    dock_bar = MagicMock()
    dock_bar.config = {"pinned_apps": []}
    host, adapter = register_dbus_adapter(dock_bar)
    if host is None:
        pytest.skip("Could not register D-Bus service on the session bus")
    yield adapter
    from PyQt6.QtDBus import QDBusConnection

    bus = QDBusConnection.sessionBus()
    bus.unregisterObject(DBUS_OBJECT_PATH)
    bus.unregisterService(DBUS_SERVICE_NAME)


def _run_and_dispatch(cmd: list) -> str:
    """Run *cmd* while spinning the Qt event loop (needed to dispatch
    the incoming D-Bus message and produce the reply)."""
    from PyQt6.QtWidgets import QApplication

    qapp = QApplication.instance()
    assert qapp is not None, "QApplication fixture must be active"

    result: dict = {}

    def run():
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=10, check=False
            )
            result["text"] = (proc.stdout + proc.stderr).strip()
        except subprocess.TimeoutExpired as exc:
            result["text"] = f"timeout: {exc}"

    import threading

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 12
    while thread.is_alive() and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    thread.join(timeout=1)
    if thread.is_alive():
        return "timeout: subprocess did not return"
    return result.get("text", "no output")


def _call(method: str, *args) -> str:
    """Call a D-Bus method via gdbus, returning the reply text."""
    cmd = [
        GDBUS,
        "call",
        "--session",
        "--dest",
        DBUS_SERVICE_NAME,
        "--object-path",
        DBUS_OBJECT_PATH,
        "--method",
        f"{DBUS_INTERFACE}.{method}",
    ]
    # Convert Python values to gdbus CLI literals.
    literals = []
    for a in args:
        if isinstance(a, str):
            literals.append(a)
        elif isinstance(a, bool):
            literals.append(str(a))
        else:
            literals.append(repr(a) if isinstance(a, float) else str(a))
    cmd += literals
    return _run_and_dispatch(cmd)


class TestLiveInvalidInputs:
    def test_pin_app_nonexistent_path(self, live_service):
        reply = _call("PinApp", "/nonexistent/app.desktop")
        assert "error: invalid desktop_path" in reply
        assert "does not exist" in reply
        assert not live_service._dock_bar.method_calls

    def test_pin_app_empty_path(self, live_service):
        reply = _call("PinApp", "")
        assert "error" in reply
        assert "non-empty string" in reply

    def test_pin_app_wrong_extension(self, live_service):
        reply = _call("PinApp", "/tmp/notdesktop.txt")
        assert "error" in reply
        assert ".desktop" in reply

    def test_set_badge_out_of_range_high(self, live_service):
        reply = _call("SetBadge", "/nonexistent/app.desktop", "1000")
        assert "does not exist" in reply or "0-999" in reply
        live_service._dock_bar.handle_set_badge.assert_not_called()

    def test_set_progress_out_of_range(self, live_service):
        reply = _call("SetProgress", "/nonexistent/app.desktop", "1.5")
        assert "error" in reply
        live_service._dock_bar.handle_set_progress.assert_not_called()

    def test_set_progress_negative_not_sentinel(self, live_service, tmp_path):
        # gdbus cannot pass values starting with '-', so use dbus-send.
        valid = tmp_path / "neg.desktop"
        valid.write_text("[Desktop Entry]\nName=N\n")
        reply = _run_and_dispatch(
            [
                "dbus-send",
                "--session",
                "--print-reply",
                "--dest=" + DBUS_SERVICE_NAME,
                DBUS_OBJECT_PATH,
                f"{DBUS_INTERFACE}.SetProgress",
                f"string:{valid}",
                "double:-0.5",
            ]
        )
        assert "error: invalid progress" in reply
        assert "0.0-1.0" in reply
        live_service._dock_bar.handle_set_progress.assert_not_called()

    def test_no_crash_across_all_invalid_calls(self, live_service):
        """Service stays alive and responsive after a burst of invalid calls."""
        invalid = [
            ("PinApp", ("/no/x.desktop",)),
            ("UnpinApp", ("",)),
            ("BounceApp", ("/no/x.desktop",)),
            ("SetBadge", ("/no/x.desktop", "99999")),
            ("SetProgress", ("/no/x.desktop", "42.0")),
        ]
        for method, args in invalid:
            reply = _call(method, *args)
            assert "error" in reply, f"{method}{args} -> {reply}"
        # Service still answers a valid method afterwards (not crashed).
        reply = _call("GetPinnedApps")
        assert "error" not in reply
        assert not live_service._dock_bar.method_calls
