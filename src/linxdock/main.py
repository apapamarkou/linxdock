"""linxdock entry point."""

import logging
import os
import sys

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from . import __version__
from .config import load_config
from .dock_window import DockWindow

logger = logging.getLogger(__name__)


def setup_logging():
    """Configure logging."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


def _layer_shell_plugin_available() -> bool:
    """True if Qt can find liblayer-shell.so in its plugin search paths."""
    from PyQt6.QtCore import QCoreApplication, QLibraryInfo

    dirs = [QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath)]
    dirs += [d for d in os.environ.get("QT_PLUGIN_PATH", "").split(os.pathsep) if d]
    dirs += QCoreApplication.libraryPaths()
    return any(
        os.path.exists(
            os.path.join(d, "wayland-shell-integration", "liblayer-shell.so")
        )
        for d in dirs
    )


def _sanitize_child_env():
    """Stop AppImage library paths leaking into launched apps (e.g. Dolphin)."""
    appdir = os.environ.get("APPDIR")
    if not appdir:
        return
    ld = os.environ.get("LD_LIBRARY_PATH", "")
    os.environ["LINXDOCK_BUNDLED_LD_LIBRARY_PATH"] = ld
    kept = [d for d in ld.split(os.pathsep) if d and not d.startswith(appdir)]
    if kept:
        os.environ["LD_LIBRARY_PATH"] = os.pathsep.join(kept)
    else:
        os.environ.pop("LD_LIBRARY_PATH", None)
    for var in ("PYTHONHOME", "PYTHONPATH", "QT_PLUGIN_PATH", "QML2_IMPORT_PATH"):
        v = os.environ.get(var, "")
        if v and appdir in v:
            os.environ.pop(var, None)


_lock = None


def _acquire_lock():
    """Take the per-user dock lock; None if another dock holds it."""
    from PyQt6.QtCore import QDir, QLockFile, QStandardPaths

    d = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.RuntimeLocation)
    if not d:
        d = QDir.tempPath()
    lock = QLockFile(os.path.join(d, "linxdock.lock"))
    lock.setStaleLockTime(0)  # never auto-break a lock held by a live process
    return lock if lock.tryLock(100) else None


def main():
    """Main entry point."""
    setup_logging()
    logger.info("Starting linxdock v%s", __version__)

    # Check for display environment
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        logger.error("=" * 60)
        logger.error("NO DISPLAY ENVIRONMENT DETECTED!")
        logger.error("linxdock requires a running X11 or Wayland display server.")
        logger.error(
            "DISPLAY and WAYLAND_DISPLAY environment variables are both empty."
        )
        logger.error("")
        logger.error("To fix this:")
        logger.error("  1. Make sure you're running in a graphical session")
        logger.error("  2. If using SSH, enable X11 forwarding: ssh -X user@host")
        logger.error("  3. If in a container, pass display variables and X11 socket")
        logger.error("=" * 60)
        sys.exit(1)

    # Configure Wayland platform and layer-shell integration before QApplication
    is_wayland_session = os.environ.get("XDG_SESSION_TYPE") == "wayland" or bool(
        os.environ.get("WAYLAND_DISPLAY")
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
            if _layer_shell_plugin_available():
                os.environ.setdefault("QT_WAYLAND_SHELL_INTEGRATION", "layer-shell")
            else:
                logger.warning(
                    "Qt layer-shell plugin not found; running as normal Wayland window"
                )
                from . import layer_shell

                layer_shell.disable()

    # Load configuration
    config = load_config()
    logger.info(
        f"Configuration loaded: position={config.position}, icon_size={config.icon_size}"
    )

    # Create Qt application
    try:
        app = QApplication(sys.argv)
        os.environ.pop("QT_WAYLAND_SHELL_INTEGRATION", None)
        if _set_qt_qpa_platform:
            os.environ.pop("QT_QPA_PLATFORM", None)
    except RuntimeError as e:
        logger.error(f"Failed to create QApplication: {e}")
        logger.error("This usually means no display server is available.")
        sys.exit(1)

    _sanitize_child_env()
    global _lock
    _lock = _acquire_lock()
    if _lock is None:
        logger.info("linxdock is already running; exiting.")
        sys.exit(0)
    try:
        import faulthandler

        faulthandler.enable()
    except Exception:
        pass
    app.setApplicationName("linxdock")
    app.setOrganizationName("linxdock")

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
            except Exception:
                logger.exception("Error during backend cleanup")

    app.aboutToQuit.connect(_cleanup)
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: app.quit())
    sig_timer = QTimer()  # lets Python run its signal handlers
    sig_timer.start(200)
    sig_timer.timeout.connect(lambda: None)

    # Run event loop
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
