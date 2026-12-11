"""
dock_bar_state.py – Running-apps state management for DockBar.

This module is an implementation detail of dock_bar.py.
The ``RunningAppsState`` mixin owns the ``running_icons`` list,
``_last_running`` cache, and ``_suppress_bounce`` flag, plus the
``update_running_apps`` method that reconciles all three.
"""

import logging

from .app_icon import AppIcon
from .desktop_entry import parse_desktop_file

logger = logging.getLogger(__name__)

# A single running window: (window_id, window_title).  The window ID is an
# X11 window id (int) when TaskManager is the source, and a KWin internal
# UUID string when KWinBackend (Wayland) is the source.
WindowEntry = tuple[int | str, str]

# Mapping of desktop file path -> running windows of that application.
RunningAppsMap = dict[str, list[WindowEntry]]


class RunningAppsState:
    """Mixin that tracks unpinned running applications for DockBar.

    Expects the following attributes to be present on ``self`` before
    ``update_running_apps`` is first called:
        config          – DockConfig instance
        pinned_icons    – list of AppIcon widgets

    And the following methods:
        _refresh_zoom()
        _place_hit_widgets()

    Initialise the owned state in your ``__init__`` by calling
    ``_init_running_apps_state()``.
    """

    def _init_running_apps_state(self) -> None:
        """Initialise running-apps state.  Call from DockBar.__init__."""
        # Unpinned app icons that are currently running.
        self.running_icons: list = []

        # Cache for the last known running-app dict (restored after _rebuild).
        self._last_running: RunningAppsMap = {}

        # First update reflects apps already running before the dock started –
        # they should not trigger the bounce animation.
        self._suppress_bounce: bool = True

    # ------------------------------------------------------------------ #

    def update_running_apps(self, apps: RunningAppsMap) -> None:
        """Reconcile running-app state against *apps*.

        Parameters
        ----------
        apps:
            Mapping of ``desktop_path`` → list of ``(window_id, title)``
            tuples for every window belonging to that application.
            ``window_id`` is an int on X11 and a string UUID on Wayland.
        """
        apps = self._canonicalize_running(apps)
        self._last_running = apps.copy()

        # --- update pinned icons -----------------------------------------
        for icon in self.pinned_icons:
            if not hasattr(icon, "app_entry"):
                continue
            dp = icon.app_entry.desktop_path
            was_running = icon.app_entry.is_running
            icon.app_entry.is_running = dp in apps

            window_info = apps.get(dp, [])
            if window_info:
                icon.app_entry.window_ids = [wid for wid, _ in window_info]
                icon.app_entry.window_titles = {
                    str(wid): title for wid, title in window_info
                }
            else:
                icon.app_entry.window_ids = []
                icon.app_entry.window_titles = {}

            if (
                not was_running
                and icon.app_entry.is_running
                and self.config.bounce_on_launch
                and not self._suppress_bounce
            ):
                icon.start_bounce()

        # --- reconcile unpinned running icons ----------------------------
        pinned_paths = {
            i.app_entry.desktop_path
            for i in self.pinned_icons
            if hasattr(i, "app_entry")
        }
        unpinned = {p: w for p, w in apps.items() if p not in pinned_paths}

        for icon in list(self.running_icons):
            if icon.app_entry.desktop_path not in unpinned:
                icon.deleteLater()
                self.running_icons.remove(icon)

        for path, wids in unpinned.items():
            existing = next(
                (i for i in self.running_icons if i.app_entry.desktop_path == path),
                None,
            )
            if existing:
                existing.app_entry.window_ids = [wid for wid, _ in wids]
                existing.app_entry.window_titles = {
                    str(wid): title for wid, title in wids
                }
                continue
            app_entry = parse_desktop_file(path)
            if app_entry:
                app_entry.is_running = True
                app_entry.window_ids = [wid for wid, _ in wids]
                app_entry.window_titles = {str(wid): title for wid, title in wids}
                icon = AppIcon(app_entry, self.config)
                icon.setParent(self)
                icon.hide()
                if self.config.bounce_on_launch and not self._suppress_bounce:
                    icon.start_bounce()
                self.running_icons.append(icon)

        self._refresh_zoom()
        self._place_hit_widgets()
        self.update()

        # Subsequent updates reflect real launches, so enable bouncing.
        self._suppress_bounce = False

    # ------------------------------------------------------------------ #

    def _canonicalize_running(self, apps: RunningAppsMap) -> RunningAppsMap:
        """Re-key running apps onto the pinned path for the same application.

        A pinned .desktop file (e.g. dragged from the Desktop) can differ from
        the path the window matcher resolves; match by realpath or basename.
        """
        import os

        pinned = [
            i.app_entry.desktop_path
            for i in self.pinned_icons
            if hasattr(i, "app_entry")
        ]
        if not pinned:
            return apps
        by_real = {os.path.realpath(p): p for p in pinned}
        by_base = {os.path.basename(p).lower(): p for p in pinned}
        out: RunningAppsMap = {}
        for path, wins in apps.items():
            if path not in pinned:
                path = by_real.get(
                    os.path.realpath(path),
                    by_base.get(os.path.basename(path).lower(), path),
                )
            out.setdefault(path, []).extend(wins)
        return out

    def is_app_running(self, desktop_path: str) -> bool:
        """Return whether *desktop_path* appears in the last running-apps snapshot."""
        return desktop_path in self._last_running

    def get_window_ids(self, desktop_path: str) -> list[int | str]:
        """Return window IDs for *desktop_path* from the last snapshot, or []."""
        return [wid for wid, _ in self._last_running.get(desktop_path, [])]

    def get_last_running_snapshot(self) -> RunningAppsMap:
        """Return a copy of the last running-apps dict."""
        return self._last_running.copy()
