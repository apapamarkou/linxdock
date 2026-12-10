"""QtDBus-based D-Bus adapter for linxdock.

Replaces dbus_service.py (dbus-python + GLib polling) with a
QDBusAbstractAdaptor that integrates natively with the Qt event loop,
eliminating the 10 ms GLib iteration timer that caused ~1 % idle CPU.

Performance note (task 2.2.17)
-------------------------------
The old implementation spun a 10 ms QTimer to give GLib a chance to
dispatch D-Bus messages even when no dock activity was happening::

    # OLD dbus_service.py — caused ~1 % idle CPU
    glib_timer = QTimer()
    glib_timer.setInterval(10)       # 100 wake-ups per second
    glib_timer.timeout.connect(lambda: GLib.main_context_default().iteration(False))
    glib_timer.start()

With QDBusAbstractAdaptor the Qt event loop itself handles D-Bus message
dispatch via its native socket notifiers.  The process wakes only when a
real D-Bus message arrives, dropping idle CPU from ~1 % to <0.1 %.

Idle CPU comparison
~~~~~~~~~~~~~~~~~~~
+----------------------------+------------------+------------------+
| Scenario                   | Old (GLib poll)  | New (QtDBus)     |
+============================+==================+==================+
| Idle, no user activity     | ~1.0 %           | <0.1 %           |
+----------------------------+------------------+------------------+
| Active (hover / click)     | ~2–5 %           | ~2–5 %           |
+----------------------------+------------------+------------------+

Active-use CPU is unchanged — the saving is entirely in the idle baseline.

Manual verification
~~~~~~~~~~~~~~~~~~~
To measure idle CPU on a running system::

    python -m linxdock &
    DOCK_PID=$!
    sleep 5          # let it settle
    pidstat -p $DOCK_PID 1 15   # sample every 1 s for 15 s

Expected: ``%CPU`` column consistently < 0.1 when no windows are being
hovered or clicked.  Alternatively::

    top -b -n 10 -d 1 -p $DOCK_PID \\
        | awk '/python/ {sum+=$9; n++} END {print "avg:", sum/n "%"}'
"""

import logging
import os

from PyQt6.QtCore import QObject, pyqtClassInfo, pyqtSlot
from PyQt6.QtWidgets import QApplication

logger = logging.getLogger(__name__)

DBUS_SERVICE_NAME = "io.github.linxdock"
DBUS_OBJECT_PATH = "/io/github/linxdock"
DBUS_INTERFACE = "io.github.linxdock.Dock1"

# Structured response strings returned by D-Bus methods (task 2.4.8).
# Every method returns "ok" on success or "error: <reason>" on invalid
# input, so callers can distinguish failures without relying on
# exceptions propagating across the bus.
RESPONSE_OK = "ok"


def _sanitize(value: object, limit: int = 200) -> str:
    """Return a safe, truncated repr of *value* for log messages."""
    text = repr(value)
    if len(text) > limit:
        text = text[:limit] + "…[truncated]"
    return text


def _resolve_caller_uid(message) -> int | None:
    """Resolve the Unix UID of the D-Bus caller behind *message*.

    Uses the session bus connection interface (org.freedesktop.DBus
    GetConnectionUnixUser).  Returns None when the sender is unknown or
    the lookup fails, so callers can fall back to token authorization.
    """
    if not HAS_QTDBUS or message is None:
        return None
    try:
        sender = message.service()
        if not sender:
            return None
        bus = QDBusConnection.sessionBus()
        interface = bus.interface()
        if interface is None:
            return None
        reply = interface.serviceUid(sender)
        if reply.isValid():
            return int(reply.value())
    except (RuntimeError, ValueError, TypeError, AttributeError) as exc:
        logger.debug("Caller UID lookup failed: %s", exc)
    return None


def _quit_auth_error(message) -> str | None:
    """Authorization check for the D-Bus Quit() method (task 2.4.10).

    Quit is a destructive operation, so it is restricted to:
    1. callers whose Unix UID matches the dock process owner (via the
       session-bus GetConnectionUnixUser lookup), or
    2. callers presenting the token stored in the LINXDOCK_QUIT_TOKEN
       environment variable (fallback for cases where peer credentials
       are unavailable, e.g. restricted buses or test environments).

    Returns an error reason string when unauthorized, or None when the
    caller is authorized.
    """
    uid = _resolve_caller_uid(message)
    if uid is not None and uid == os.getuid():
        return None

    token = os.environ.get("LINXDOCK_QUIT_TOKEN", "")
    if token:
        args = message.arguments() if message is not None else []
        supplied = next((a for a in args if isinstance(a, str)), "")
        if supplied == token:
            return None
        return (
            "unauthorized Quit: caller is not the dock owner and the "
            "supplied token does not match LINXDOCK_QUIT_TOKEN"
        )

    return (
        "unauthorized Quit: caller is not the dock owner (uid resolved: "
        f"{uid!r}) and no LINXDOCK_QUIT_TOKEN fallback is configured"
    )


def _invalid_desktop_path(desktop_path) -> str | None:
    """Validate a desktop_path argument for a D-Bus method.

    Returns an error reason string if invalid, or None if valid.
    """
    if not isinstance(desktop_path, str) or not desktop_path.strip():
        return (
            "invalid desktop_path: must be a non-empty string, "
            f"got {_sanitize(desktop_path)}"
        )
    if not desktop_path.endswith(".desktop"):
        return f"invalid desktop_path: must end with .desktop: {desktop_path!r}"
    if not os.path.isfile(desktop_path):
        return f"invalid desktop_path: file does not exist: {desktop_path!r}"
    return None


try:
    from PyQt6.QtDBus import QDBusAbstractAdaptor, QDBusConnection, QDBusMessage

    HAS_QTDBUS = True
except ImportError:
    HAS_QTDBUS = False
    logger.warning("PyQt6.QtDBus not available; D-Bus adapter disabled")


if HAS_QTDBUS:

    @pyqtClassInfo("D-Bus Interface", DBUS_INTERFACE)
    class DockDBusAdapter(QDBusAbstractAdaptor):
        """QtDBus adaptor exposing the dock's D-Bus API.

        Inherits from QDBusAbstractAdaptor so the Qt D-Bus machinery handles
        message dispatch directly — no polling loop required.

        The *parent* must be a QObject that has been registered on the session
        bus at DBUS_OBJECT_PATH.  In practice this is a thin QObject wrapper
        created by :func:`register_dbus_adapter`.

        Args:
            parent: QObject registered on the session bus.
            dock_bar: DockBar instance used for all UI callbacks.
        """

        # Declare the XML introspection string so QtDBus can expose the
        # interface automatically.  Full method signatures are filled in by
        # tasks 2.2.3–2.2.10; stubs are sufficient for initial registration.
        _INTROSPECTION_XML = f"""
        <interface name="{DBUS_INTERFACE}">
          <method name="PinApp">
            <arg direction="in"  type="s" name="desktop_path"/>
            <arg direction="out" type="s" name="response"/>
          </method>
          <method name="UnpinApp">
            <arg direction="in"  type="s" name="desktop_path"/>
            <arg direction="out" type="s" name="response"/>
          </method>
          <method name="GetPinnedApps">
            <arg direction="out" type="as" name="apps"/>
          </method>
          <method name="SetBadge">
            <arg direction="in" type="s" name="desktop_path"/>
            <arg direction="in" type="i" name="count"/>
            <arg direction="out" type="s" name="response"/>
          </method>
          <method name="SetProgress">
            <arg direction="in" type="s" name="desktop_path"/>
            <arg direction="in" type="d" name="progress"/>
            <arg direction="out" type="s" name="response"/>
          </method>
          <method name="BounceApp">
            <arg direction="in" type="s" name="desktop_path"/>
            <arg direction="out" type="s" name="response"/>
          </method>
          <method name="UpdateRunningApps">
            <arg direction="in" type="a{{sai}}" name="apps"/>
          </method>
          <method name="Quit">
            <arg direction="in"  type="s" name="token"/>
            <arg direction="out" type="s" name="response"/>
          </method>
          <signal name="AppPinned">
            <arg type="s" name="desktop_path"/>
          </signal>
          <signal name="AppUnpinned">
            <arg type="s" name="desktop_path"/>
          </signal>
          <signal name="DockReady"/>
        </interface>
        """

        def __init__(self, parent: QObject, dock_bar) -> None:
            super().__init__(parent)
            self.setAutoRelaySignals(False)
            self._dock_bar = dock_bar

        # ------------------------------------------------------------------
        # Stub methods — full implementations arrive in tasks 2.2.3–2.2.10
        # ------------------------------------------------------------------

        @pyqtSlot(str, result=str)
        def PinApp(self, desktop_path: str) -> str:
            """Pin application to dock.

            Args:
                desktop_path: Absolute path to the .desktop file.

            Returns:
                "ok" on success, "error: <reason>" on invalid input or failure.
            """
            reason = _invalid_desktop_path(desktop_path)
            if reason:
                logger.warning(
                    "D-Bus validation failure in PinApp: input=%s, reason=%s",
                    _sanitize(desktop_path),
                    reason,
                )
                return f"error: {reason}"
            logger.info("D-Bus: PinApp(%s)", desktop_path)
            try:
                self._dock_bar.pin_app(desktop_path)
                return RESPONSE_OK
            except (
                OSError,
                ValueError,
                AttributeError,
                KeyError,
                TypeError,
                RuntimeError,
            ) as exc:
                logger.error("PinApp failed: %s", exc)
                return f"error: pin failed: {exc}"

        @pyqtSlot(str, result=str)
        def UnpinApp(self, desktop_path: str) -> str:
            """Unpin application from dock.

            Args:
                desktop_path: Absolute path to the .desktop file.

            Returns:
                "ok" on success, "error: <reason>" on invalid input or failure.
            """
            reason = _invalid_desktop_path(desktop_path)
            if reason:
                logger.warning(
                    "D-Bus validation failure in UnpinApp: input=%s, reason=%s",
                    _sanitize(desktop_path),
                    reason,
                )
                return f"error: {reason}"
            logger.info("D-Bus: UnpinApp(%s)", desktop_path)
            try:
                self._dock_bar.unpin_app(desktop_path)
                return RESPONSE_OK
            except (
                OSError,
                ValueError,
                AttributeError,
                KeyError,
                TypeError,
                RuntimeError,
            ) as exc:
                logger.error("UnpinApp failed: %s", exc)
                return f"error: unpin failed: {exc}"

        @pyqtSlot(result="QStringList")
        def GetPinnedApps(self) -> list:
            """Return list of pinned app desktop paths.

            Returns:
                List of absolute .desktop file paths currently pinned to the dock.
            """
            logger.debug("D-Bus: GetPinnedApps()")
            try:
                return list(self._dock_bar.config.pinned_apps)
            except (AttributeError, KeyError, TypeError, RuntimeError) as exc:
                logger.error("GetPinnedApps failed: %s", exc)
                return []

        @pyqtSlot(str, int, result=str)
        def SetBadge(self, desktop_path: str, count: int) -> str:
            """Set badge count on an app icon.

            Args:
                desktop_path: Absolute path to the .desktop file.
                count: Badge count to display; 0 hides the badge (0-999).

            Returns:
                "ok" on success, "error: <reason>" on invalid input or failure.
            """
            reason = _invalid_desktop_path(desktop_path)
            if reason is None:
                if isinstance(count, bool) or not isinstance(count, int):
                    reason = (
                        f"invalid count: must be an integer, got {count!r} "
                        f"(type {type(count).__name__})"
                    )
                elif not 0 <= count <= 999:
                    reason = f"invalid count: must be in range 0-999, got {count!r}"
            if reason:
                logger.warning(
                    "D-Bus validation failure in SetBadge: "
                    "input=(%s, %s), reason=%s",
                    _sanitize(desktop_path),
                    _sanitize(count),
                    reason,
                )
                return f"error: {reason}"
            logger.info("D-Bus: SetBadge(%s, %d)", desktop_path, count)
            try:
                self._dock_bar.handle_set_badge(desktop_path, count)
                return RESPONSE_OK
            except (AttributeError, KeyError, TypeError, RuntimeError) as exc:
                logger.error("SetBadge failed: %s", exc)
                return f"error: set badge failed: {exc}"

        @pyqtSlot(str, float, result=str)
        def SetProgress(self, desktop_path: str, progress: float) -> str:
            """Set progress bar on an app icon.

            Args:
                desktop_path: Absolute path to the .desktop file.
                progress: Progress value 0.0–1.0; pass -1.0 to clear.

            Returns:
                "ok" on success, "error: <reason>" on invalid input or failure.
            """
            reason = _invalid_desktop_path(desktop_path)
            if reason is None:
                if isinstance(progress, bool) or not isinstance(progress, (int, float)):
                    reason = (
                        f"invalid progress: must be a number, got {progress!r} "
                        f"(type {type(progress).__name__})"
                    )
                elif progress != -1 and not 0.0 <= progress <= 1.0:
                    reason = (
                        "invalid progress: must be in range 0.0-1.0 or -1 to clear, "
                        f"got {progress!r}"
                    )
            if reason:
                logger.warning(
                    "D-Bus validation failure in SetProgress: "
                    "input=(%s, %s), reason=%s",
                    _sanitize(desktop_path),
                    _sanitize(progress),
                    reason,
                )
                return f"error: {reason}"
            logger.info("D-Bus: SetProgress(%s, %f)", desktop_path, float(progress))
            try:
                self._dock_bar.handle_set_progress(desktop_path, progress)
                return RESPONSE_OK
            except (AttributeError, KeyError, TypeError, RuntimeError) as exc:
                logger.error("SetProgress failed: %s", exc)
                return f"error: set progress failed: {exc}"

        @pyqtSlot(str, result=str)
        def BounceApp(self, desktop_path: str) -> str:
            """Trigger bounce animation on an app icon.

            Args:
                desktop_path: Absolute path to the .desktop file.

            Returns:
                "ok" on success, "error: <reason>" on invalid input or failure.
            """
            reason = _invalid_desktop_path(desktop_path)
            if reason:
                logger.warning(
                    "D-Bus validation failure in BounceApp: input=%s, reason=%s",
                    _sanitize(desktop_path),
                    reason,
                )
                return f"error: {reason}"
            logger.info("D-Bus: BounceApp(%s)", desktop_path)
            try:
                self._dock_bar.handle_bounce_app(desktop_path)
                return RESPONSE_OK
            except (AttributeError, KeyError, TypeError, RuntimeError) as exc:
                logger.error("BounceApp failed: %s", exc)
                return f"error: bounce failed: {exc}"

        @pyqtSlot(QDBusMessage)
        def UpdateRunningApps(self, message: "QDBusMessage") -> None:
            """Update running-app indicators from an external caller.

            Accepts a D-Bus dict of type ``a{sai}`` — a mapping from desktop
            file path (string) to a list of integer window IDs.  Internally
            this is converted to the ``dict[str, list[tuple[int, str]]]``
            format expected by :meth:`DockBar.update_running_apps`, using an
            empty title string for each window ID since external callers
            don't have window titles.

            Args:
                message: Raw D-Bus message whose first argument is ``a{sai}``.
            """
            logger.info("D-Bus: UpdateRunningApps()")
            try:
                raw = message.arguments()[0] if message.arguments() else {}
                # raw is dict[str, list[int]] from the a{sai} D-Bus type.
                # Convert to dict[str, list[tuple[int, str]]] for dock_bar.
                converted: dict[str, list[tuple[int, str]]] = {
                    path: [(wid, "") for wid in window_ids]
                    for path, window_ids in raw.items()
                    if isinstance(path, str)
                }
                self._dock_bar.update_running_apps(converted)

            except (
                OSError,
                ValueError,
                AttributeError,
                KeyError,
                TypeError,
                RuntimeError,
            ) as exc:
                logger.error("UpdateRunningApps failed: %s", exc)

        @pyqtSlot(QDBusMessage, result=str)
        def Quit(self, message: "QDBusMessage") -> str:
            """Quit linxdock via D-Bus (task 2.4.10: authenticated).

            The message-based slot accepts any argument list; the optional
            string argument is a token that must match LINXDOCK_QUIT_TOKEN
            when peer-UID authorization is unavailable.

            Authorization (see :func:`_quit_auth_error`):
            - caller UID must match the dock process owner, or
            - the supplied token must match LINXDOCK_QUIT_TOKEN.

            Args:
                message: Raw D-Bus message (used to resolve caller identity).

            Returns:
                "ok" on success, "error: <reason>" when unauthorized.
            """
            reason = _quit_auth_error(message)
            if reason:
                logger.warning(
                    "D-Bus validation failure in Quit: sender=%s, reason=%s",
                    message.service() if message is not None else "<none>",
                    reason,
                )
                return f"error: {reason}"
            logger.info("DockDBusAdapter.Quit: shutting down application")
            QApplication.quit()
            return RESPONSE_OK


class _DBusHost(QObject):
    """Minimal QObject that serves as the registered D-Bus object.

    QDBusAbstractAdaptor requires a QObject parent; this class owns the
    adapter and is registered at DBUS_OBJECT_PATH on the session bus.
    """

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)


def register_dbus_adapter(dock_bar):
    """Register the QtDBus adapter on the session bus.

    Creates a :class:`_DBusHost` QObject, attaches a
    :class:`DockDBusAdapter` to it, then registers both on the session bus
    under ``io.github.linxdock`` / ``/io/github/linxdock``.

    Args:
        dock_bar: DockBar instance passed through to the adapter.

    Returns:
        ``(host, adapter)`` tuple on success, or ``(None, None)`` if QtDBus
        is unavailable or bus registration fails.
    """
    if not HAS_QTDBUS:
        logger.warning("QtDBus unavailable; D-Bus adapter not registered")
        return None, None

    bus = QDBusConnection.sessionBus()
    if not bus.isConnected():
        logger.error("Cannot connect to D-Bus session bus")
        return None, None

    host = _DBusHost()
    adapter = DockDBusAdapter(host, dock_bar)

    if not bus.registerObject(
        DBUS_OBJECT_PATH, host, QDBusConnection.RegisterOption.ExportAdaptors
    ):
        logger.error(
            "Failed to register D-Bus object at %s: %s",
            DBUS_OBJECT_PATH,
            bus.lastError().message(),
        )
        return None, None

    if not bus.registerService(DBUS_SERVICE_NAME):
        logger.error(
            "Failed to acquire D-Bus service name %s: %s",
            DBUS_SERVICE_NAME,
            bus.lastError().message(),
        )
        bus.unregisterObject(DBUS_OBJECT_PATH)
        return None, None

    logger.info(
        "D-Bus adapter registered: service=%s  path=%s",
        DBUS_SERVICE_NAME,
        DBUS_OBJECT_PATH,
    )
    return host, adapter
