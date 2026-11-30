"""linxdock entry point."""

import logging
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
    app = QApplication(sys.argv)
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

    # Run event loop
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
