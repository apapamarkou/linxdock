"""D-Bus service for external control."""

import logging
from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot

try:
    import dbus
    import dbus.service
    HAS_DBUS = True
except ImportError:
    HAS_DBUS = False

logger = logging.getLogger(__name__)

if not HAS_DBUS:
    logger.warning("dbus-python not available, D-Bus service disabled")


DBUS_BUS_NAME = 'com.example.linxdock'
DBUS_OBJECT_PATH = '/com/example/linxdock/Dock'
DBUS_INTERFACE = 'com.example.linxdock.Dock1'


class DBusSignalEmitter(QObject):
    """Signal emitter to marshal D-Bus calls to Qt main thread."""

    pin_app = pyqtSignal(str)
    unpin_app = pyqtSignal(str)
    set_badge = pyqtSignal(str, int)
    set_progress = pyqtSignal(str, float)
    bounce_app = pyqtSignal(str)
    quit_app = pyqtSignal()


if HAS_DBUS:
    class DockDBusService(dbus.service.Object):
        """D-Bus service object for linxdock."""

        def __init__(self, dock_bar, signal_emitter):
            """Initialize D-Bus service.

            Args:
                dock_bar: DockBar instance to control
                signal_emitter: DBusSignalEmitter instance
            """
            self.dock_bar = dock_bar
            self.signal_emitter = signal_emitter

            try:
                bus_name = dbus.service.BusName(DBUS_BUS_NAME, bus=dbus.SessionBus())
                super().__init__(bus_name, DBUS_OBJECT_PATH)
                logger.info(f"D-Bus service registered: {DBUS_BUS_NAME}")
            except dbus.exceptions.DBusException as e:
                logger.error(f"Failed to register D-Bus service: {e}")
                raise

        @dbus.service.method(DBUS_INTERFACE, in_signature='s', out_signature='b')
        def PinApp(self, desktop_path):
            """Pin application to dock.

            Args:
                desktop_path: Absolute path to .desktop file

            Returns:
                True if successful, False otherwise
            """
            logger.info(f"D-Bus: PinApp({desktop_path})")
            try:
                self.signal_emitter.pin_app.emit(desktop_path)
                return True
            except Exception as e:
                logger.error(f"PinApp failed: {e}")
                return False

        @dbus.service.method(DBUS_INTERFACE, in_signature='s', out_signature='b')
        def UnpinApp(self, desktop_path):
            """Unpin application from dock.

            Args:
                desktop_path: Absolute path to .desktop file

            Returns:
                True if successful, False otherwise
            """
            logger.info(f"D-Bus: UnpinApp({desktop_path})")
            try:
                self.signal_emitter.unpin_app.emit(desktop_path)
                return True
            except Exception as e:
                logger.error(f"UnpinApp failed: {e}")
                return False

        @dbus.service.method(DBUS_INTERFACE, in_signature='', out_signature='as')
        def GetPinnedApps(self):
            """Get list of pinned apps.

            Returns:
                List of .desktop file paths
            """
            logger.debug("D-Bus: GetPinnedApps()")
            return dbus.Array(self.dock_bar.config.pinned_apps, signature='s')

        @dbus.service.method(DBUS_INTERFACE, in_signature='si', out_signature='')
        def SetBadge(self, desktop_path, count):
            """Set badge count on app icon.

            Args:
                desktop_path: .desktop file path
                count: Badge count (0 to hide)
            """
            logger.info(f"D-Bus: SetBadge({desktop_path}, {count})")
            self.signal_emitter.set_badge.emit(desktop_path, count)

        @dbus.service.method(DBUS_INTERFACE, in_signature='sd', out_signature='')
        def SetProgress(self, desktop_path, progress):
            """Set progress bar on app icon.

            Args:
                desktop_path: .desktop file path
                progress: Progress value 0.0-1.0 (-1.0 to hide)
            """
            logger.info(f"D-Bus: SetProgress({desktop_path}, {progress})")
            self.signal_emitter.set_progress.emit(desktop_path, progress)

        @dbus.service.method(DBUS_INTERFACE, in_signature='s', out_signature='')
        def BounceApp(self, desktop_path):
            """Trigger bounce animation on app icon.

            Args:
                desktop_path: .desktop file path
            """
            logger.info(f"D-Bus: BounceApp({desktop_path})")
            self.signal_emitter.bounce_app.emit(desktop_path)

        @dbus.service.method(DBUS_INTERFACE, in_signature='', out_signature='')
        def Quit(self):
            """Quit linxdock."""
            logger.info("D-Bus: Quit()")
            self.signal_emitter.quit_app.emit()

        @dbus.service.signal(DBUS_INTERFACE, signature='s')
        def AppPinned(self, desktop_path):
            """Signal emitted when app is pinned."""
            pass

        @dbus.service.signal(DBUS_INTERFACE, signature='s')
        def AppUnpinned(self, desktop_path):
            """Signal emitted when app is unpinned."""
            pass

        @dbus.service.signal(DBUS_INTERFACE, signature='')
        def DockReady(self):
            """Signal emitted when dock is ready."""
            pass


def register_dbus_service(dock_bar):
    """Register D-Bus service if available.

    Args:
        dock_bar: DockBar instance

    Returns:
        DockDBusService instance or None if unavailable
    """
    if not HAS_DBUS:
        logger.warning("D-Bus not available, service not registered")
        return None

    try:
        signal_emitter = DBusSignalEmitter()
        service = DockDBusService(dock_bar, signal_emitter)
        
        # Connect signals to slots in the Qt main thread
        signal_emitter.pin_app.connect(dock_bar.pin_app)
        signal_emitter.unpin_app.connect(dock_bar.unpin_app)
        signal_emitter.set_badge.connect(dock_bar.handle_set_badge)
        signal_emitter.set_progress.connect(dock_bar.handle_set_progress)
        signal_emitter.bounce_app.connect(dock_bar.handle_bounce_app)
        def _quit_app():
            logger.info("Quit signal received")
            from PyQt6.QtWidgets import QApplication
            QApplication.quit()

        signal_emitter.quit_app.connect(_quit_app)
        
        logger.info("D-Bus service registered successfully")
        return service
    except Exception as e:
        logger.error(f"Failed to register D-Bus service: {e}")
        return None