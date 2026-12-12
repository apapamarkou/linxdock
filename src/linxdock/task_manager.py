"""Task manager for detecting running windows."""

import logging
from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal

try:
    import Xlib
    import Xlib.display
    import Xlib.X

    HAS_XLIB = True
except ImportError:
    HAS_XLIB = False

logger = logging.getLogger(__name__)

if not HAS_XLIB:
    logger.warning("python-xlib not available, running app detection disabled")


@dataclass
class WindowInfo:
    """Information about a running window."""

    window_id: int
    title: str
    wm_class: str
    wm_instance: str = ""
    desktop_path: str | None = None
    workspace: int = 0
    is_minimized: bool = False
    is_active: bool = False


class TaskManager(QThread):
    """Background thread to detect running windows."""

    running_apps_changed = pyqtSignal(dict)  # desktop_path -> [(window_id, title)]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.running = True
        self.display = None
        # Shared .desktop index for window→app matching (same one KWinBackend uses)
        try:
            from .desktop_entry import DesktopIndex

            self.desktop_index = DesktopIndex()
        except (ImportError, ValueError, OSError) as e:
            logger.warning(f"DesktopIndex unavailable: {e}")
            self.desktop_index = None

    def run(self):
        """Main thread loop."""
        if not HAS_XLIB:
            logger.error("Cannot start TaskManager: python-xlib not available")
            return

        try:
            self.display = Xlib.display.Display()
            logger.info("TaskManager started")
        except Exception as e:  # Xlib raises DisplayNameError/ConnectionClosedError
            logger.error(f"Failed to connect to X display: {e}")
            return

        while self.running:
            try:
                windows = self.get_running_windows_x11()
                # Group by desktop_path (approximate matching)
                apps = self.group_windows_by_app(windows)
                self.running_apps_changed.emit(apps)
            except RuntimeError as e:
                logger.error(f"TaskManager error: {e}")

            # Sleep 2 seconds
            self.msleep(2000)

        if self.display:
            self.display.close()
        logger.info("TaskManager stopped")

    def stop(self):
        """Stop the task manager thread."""
        self.running = False

    def get_running_windows_x11(self) -> list[WindowInfo]:
        """Get list of running windows from X11."""
        if not self.display:
            return []

        root = self.display.screen().root

        # Get _NET_CLIENT_LIST
        try:
            client_list_atom = self.display.intern_atom("_NET_CLIENT_LIST")
            client_list = root.get_full_property(
                client_list_atom, Xlib.X.AnyPropertyType
            )

            if not client_list:
                return []

            windows = []
            for window_id in client_list.value:
                try:
                    window = self.display.create_resource_object("window", window_id)

                    # Get WM_CLASS (instance, class)
                    instance, cls = self.get_window_class(window)

                    # Get title
                    title = self.get_window_title(window)

                    # Skip if no class (probably not a real app window)
                    if not cls and not instance:
                        continue

                    # Read _NET_WM_ALLOWED_ACTIONS to skip dock/panel-type windows
                    # (kept simple: any normal client with a class counts)

                    windows.append(
                        WindowInfo(
                            window_id=window_id,
                            title=title,
                            wm_class=cls,
                            wm_instance=instance,
                            desktop_path=None,  # Will match later
                        )
                    )
                except (Xlib.error.XError, AttributeError) as e:
                    logger.debug(f"Failed to get window info for {window_id}: {e}")
                    continue

            logger.debug(f"Found {len(windows)} windows")
            return windows

        except (Xlib.error.XError, AttributeError) as e:
            logger.error(f"Failed to get client list: {e}")
            return []

    def get_window_class(self, window) -> tuple[str, str]:
        """Get WM_CLASS property.

        Returns:
            (instance, class) tuple — both lowercased strings, empty if unavailable.
        """
        try:
            wm_class = window.get_wm_class()
            if wm_class:
                instance = (wm_class[0] or "").lower()
                cls = (wm_class[1] if len(wm_class) > 1 else wm_class[0] or "").lower()
                return instance, cls
        except (Xlib.error.XError, AttributeError):
            pass
        return "", ""

    def get_window_title(self, window) -> str:
        """Get window title (_NET_WM_NAME or WM_NAME)."""
        try:
            # Try _NET_WM_NAME first (UTF-8)
            net_wm_name_atom = window.display.intern_atom("_NET_WM_NAME")
            prop = window.get_full_property(net_wm_name_atom, Xlib.X.AnyPropertyType)
            if prop:
                return prop.value.decode("utf-8")
        except (Xlib.error.XError, UnicodeDecodeError, AttributeError):
            pass

        try:
            # Fall back to WM_NAME
            wm_name = window.get_wm_name()
            if wm_name:
                return wm_name
        except (Xlib.error.XError, AttributeError):
            pass

        return ""

    def group_windows_by_app(
        self, windows: list[WindowInfo]
    ) -> dict[str, list[tuple[int, str]]]:
        """Group windows by desktop app using the DesktopIndex.

        Matching falls back to a small hard-coded map when the index is
        unavailable.

        Returns:
            dict mapping desktop_path to list of (window_id, title) tuples
        """
        apps = {}
        for window in windows:
            desktop_path = None
            if self.desktop_index is not None:
                try:
                    # Match by instance (WM_CLASS[0]) first, then class —
                    # instance often matches StartupWMClass / exec basename.
                    for candidate in (window.wm_instance, window.wm_class):
                        if not candidate:
                            continue
                        desktop_path = self.desktop_index.match(
                            "", candidate, candidate
                        )
                        if desktop_path:
                            break
                except (ValueError, KeyError, AttributeError) as e:
                    logger.debug(f"DesktopIndex.match failed: {e}")

            if not desktop_path:
                desktop_path = _FALLBACK_CLASS_TO_DESKTOP.get(
                    window.wm_class
                ) or _FALLBACK_CLASS_TO_DESKTOP.get(window.wm_instance)

            if desktop_path and Path(desktop_path).exists():
                if desktop_path not in apps:
                    apps[desktop_path] = []
                apps[desktop_path].append((window.window_id, window.title))

        return apps


# Minimal fallback used only when the DesktopIndex cannot be built
_FALLBACK_CLASS_TO_DESKTOP = {
    "firefox": "/usr/share/applications/firefox.desktop",
    "Firefox": "/usr/share/applications/firefox.desktop",
    "Google-chrome": "/usr/share/applications/google-chrome.desktop",
    "Chromium": "/usr/share/applications/chromium.desktop",
    "Nautilus": "/usr/share/applications/org.gnome.Nautilus.desktop",
    "org.gnome.Nautilus": "/usr/share/applications/org.gnome.Nautilus.desktop",
    "Gnome-terminal": "/usr/share/applications/org.gnome.Terminal.desktop",
    "gnome-terminal-server": "/usr/share/applications/org.gnome.Terminal.desktop",
    "code": "/usr/share/applications/code.desktop",
    "Code": "/usr/share/applications/code.desktop",
}
