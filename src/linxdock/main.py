"""linxdock entry point."""

import logging
import os
import sys

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from .config import load_config
from .dock_window import DockWindow

logger = logging.getLogger(__name__)

# Setup D-Bus GLib main loop integration
try:
    import dbus.mainloop.glib
    from gi.repository import GLib
    HAS_DBUS = True
except ImportError:
    HAS_DBUS = False


def setup_logging():
    """Configure logging."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


def main():
    """Main entry point."""
    setup_logging()
    logger.info("Starting linxdock v0.1.0")

    # Check for display environment
    if not os.environ.get('DISPLAY') and not os.environ.get('WAYLAND_DISPLAY'):
        logger.error("=" * 60)
        logger.error("NO DISPLAY ENVIRONMENT DETECTED!")
        logger.error("linxdock requires a running X11 or Wayland display server.")
        logger.error("DISPLAY and WAYLAND_DISPLAY environment variables are both empty.")
        logger.error("")
        logger.error("To fix this:")
        logger.error("  1. Make sure you're running in a graphical session")
        logger.error("  2. If using SSH, enable X11 forwarding: ssh -X user@host")
        logger.error("  3. If in a container, pass display variables and X11 socket")
        logger.error("=" * 60)
        sys.exit(1)

    # Configure Wayland platform and layer-shell integration before QApplication
    is_wayland_session = (
        os.environ.get("XDG_SESSION_TYPE") == "wayland"
        or bool(os.environ.get("WAYLAND_DISPLAY"))
    )
    _set_qt_qpa_platform = False
    if is_wayland_session:
        if "QT_QPA_PLATFORM" not in os.environ:
            os.environ["QT_QPA_PLATFORM"] = "wayland"
            _set_qt_qpa_platform = True
        is_gnome = "gnome" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
        if is_gnome:
            logger.warning(
                "GNOME/Mutter has no layer-shell: dock cannot reserve screen space; "
                "running as normal window"
            )
        else:
            os.environ.setdefault("QT_WAYLAND_SHELL_INTEGRATION", "layer-shell")

    # Load configuration
    config = load_config()
    logger.info(
        f"Configuration loaded: position={config.position}, icon_size={config.icon_size}"
    )

    # Setup D-Bus mainloop (must be before QApplication)
    if HAS_DBUS:
        dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
        logger.info("D-Bus GLib mainloop initialized")

    # Create Qt application
    try:
        app = QApplication(sys.argv)
        os.environ.pop("QT_WAYLAND_SHELL_INTEGRATION", None)
        if _set_qt_qpa_platform:
            os.environ.pop("QT_QPA_PLATFORM", None)
    except Exception as e:
        logger.error(f"Failed to create QApplication: {e}")
        logger.error("This usually means no display server is available.")
        sys.exit(1)

    app.setApplicationName("linxdock")
    app.setOrganizationName("linxdock")

    # Integrate GLib main loop with Qt event loop
    if HAS_DBUS:
        glib_timer = QTimer()
        glib_timer.setInterval(10)  # Process GLib events every 10ms
        glib_timer.timeout.connect(lambda: GLib.MainContext.default().iteration(False))
        glib_timer.start()
        logger.info("GLib mainloop integrated with Qt")

    # Create dock window
    dock_window = DockWindow(config)
    dock_window.show()

    logger.info("Dock window shown, entering event loop")
    logger.info(f"Window geometry: {dock_window.geometry()}")
    logger.info(f"Window visible: {dock_window.isVisible()}")

    # Ensure KWin scripts are unloaded on quit and on Ctrl+C / SIGTERM
    import signal
    cleanup_done = False
    def _cleanup():
        nonlocal cleanup_done
        if cleanup_done:
            logger.debug("Cleanup already performed, skipping")
            return
        cleanup_done = True
        logger.info("Performing cleanup")
        backend = getattr(dock_window, "kwin_backend", None)
        if backend is not None:
            try:
                backend.stop()
                logger.info("Backend cleanup completed")
            except Exception as e:
                logger.error(f"Error during backend cleanup: {e}", exc_info=True)
    app.aboutToQuit.connect(_cleanup)
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: app.quit())
    sig_timer = QTimer()          # lets Python run its signal handlers
    sig_timer.start(200)
    sig_timer.timeout.connect(lambda: None)

    # Run event loop
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
