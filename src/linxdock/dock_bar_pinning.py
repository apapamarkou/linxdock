"""Pin/unpin logic for DockBar, extracted as a mixin.

This module is an implementation detail of dock_bar.py.
All public methods on DockBar that modify pinned items live here.
"""

import logging

from PyQt6.QtCore import QEasingCurve, QParallelAnimationGroup, QPropertyAnimation

logger = logging.getLogger(__name__)

# Marker stored in config.pinned_apps to represent a separator slot
SEPARATOR_TOKEN = "::separator::"


class DockBarPinning:
    """Mixin that provides pin/unpin/reorder/folder management for DockBar.

    Expects the following attributes to be present on ``self``:
        config          – DockConfig instance
        pinned_icons    – list of AppIcon / FolderIcon widgets
        running_icons   – list of unpinned AppIcon widgets
        home_folder_icons – list of HomeDirFolderIcon widgets
    And the following methods:
        _save_config()
        _rebuild()
        _place_hit_widgets()
    """

    # ------------------------------------------------------------------ #
    #  Pin / Unpin
    # ------------------------------------------------------------------ #

    def pin_app(self, desktop_path: str, index: int | None = None):
        if desktop_path in self.config.pinned_apps:
            return
        from pathlib import Path

        if not Path(desktop_path).exists():
            logger.warning(f"Desktop file not found, cannot pin: {desktop_path}")
            return
        if len([p for p in self.config.pinned_apps if p != SEPARATOR_TOKEN]) >= 50:
            from PyQt6.QtWidgets import QMessageBox

            QMessageBox.warning(
                self, "Too Many Pinned Apps", "Maximum 50 pinned apps allowed."
            )
            return
        from .desktop_entry import parse_desktop_file

        app_entry = parse_desktop_file(desktop_path)
        if not app_entry:
            return

        if index is None:
            self.config.pinned_apps.append(desktop_path)
        else:
            self.config.pinned_apps.insert(index, desktop_path)

        self._persist()
        self._rebuild()

    def unpin_app(self, desktop_path: str):
        if desktop_path not in self.config.pinned_apps:
            return
        self.config.pinned_apps.remove(desktop_path)
        self._persist()
        self._rebuild()

    # ------------------------------------------------------------------ #
    #  Separator
    # ------------------------------------------------------------------ #

    def add_separator(self, index: int | None = None):
        """Insert a visual separator into the pinned list."""
        if index is None:
            self.config.pinned_apps.append(SEPARATOR_TOKEN)
        else:
            self.config.pinned_apps.insert(index, SEPARATOR_TOKEN)
        self._persist()
        self._rebuild()

    # ------------------------------------------------------------------ #
    #  Named folders
    # ------------------------------------------------------------------ #

    def add_folder(self, name: str, children: list[str] | None = None):
        """Create a new folder and optionally populate it."""
        children = children or []
        if name in self.config.pinned_folders:
            n = 2
            while f"{name} {n}" in self.config.pinned_folders:
                n += 1
            name = f"{name} {n}"
        self.config.pinned_folders[name] = children
        self._persist()
        self._rebuild()

    def remove_folder(self, name: str):
        """Remove a folder from the config and dock."""
        if name not in self.config.pinned_folders:
            return
        del self.config.pinned_folders[name]
        self._persist()
        self._rebuild()

    def add_app_to_folder(self, folder_name: str, desktop_path: str):
        """Append a .desktop path to an existing folder."""
        if folder_name not in self.config.pinned_folders:
            return
        if desktop_path in self.config.pinned_folders[folder_name]:
            return
        self.config.pinned_folders[folder_name].append(desktop_path)
        self._persist()
        self._rebuild()

    # ------------------------------------------------------------------ #
    #  Home-directory folders
    # ------------------------------------------------------------------ #

    def add_home_folder(self, folder_path: str):
        """Add a filesystem directory folder to the dock."""
        if folder_path in self.config.pinned_home_folders:
            return
        self.config.pinned_home_folders.append(folder_path)
        self._persist()
        self._rebuild()

    def remove_home_folder(self, folder_path: str):
        """Remove a filesystem directory folder from the dock."""
        if folder_path not in self.config.pinned_home_folders:
            return
        self.config.pinned_home_folders.remove(folder_path)
        self.config.home_folder_views.pop(folder_path, None)
        self._persist()
        self._rebuild()

    # ------------------------------------------------------------------ #
    #  Reorder
    # ------------------------------------------------------------------ #

    def reorder_folder(self, folder_name: str, new_index: int):
        """Reorder a named folder within pinned_folders.

        ``new_index`` counts Folder_Icon slots (0-based).  Drops outside the
        Folder_Zone (new_index == -1) are silently ignored.
        """
        if new_index < 0:
            return
        keys = list(self.config.pinned_folders.keys())
        if folder_name not in keys:
            return
        old_index = keys.index(folder_name)
        new_index = max(0, min(new_index, len(keys) - 1))
        if old_index == new_index:
            return
        keys.insert(new_index, keys.pop(old_index))
        self.config.pinned_folders = {k: self.config.pinned_folders[k] for k in keys}
        self._persist()
        self._rebuild()

    def reorder_home_folder(self, folder_path: str, new_index: int):
        """Reorder a home-directory folder within pinned_home_folders.

        ``new_index`` counts HomeDirFolderIcon slots (0-based).  Drops
        outside the Folder_Zone (new_index == -1) are silently ignored.
        """
        if new_index < 0:
            return
        paths = self.config.pinned_home_folders
        if folder_path not in paths:
            return
        old_index = paths.index(folder_path)
        new_index = max(0, min(new_index, len(paths) - 1))
        if old_index == new_index:
            return
        paths.insert(new_index, paths.pop(old_index))
        self._persist()
        self._rebuild()

    def reorder_pinned_app(self, desktop_path: str, new_index: int):
        """new_index counts pinned *app* slots (separators/folders excluded)."""
        try:
            old = self.config.pinned_apps.index(desktop_path)
        except ValueError:
            return
        n_apps = sum(1 for p in self.config.pinned_apps if p != SEPARATOR_TOKEN)
        new_index = max(0, min(new_index, n_apps))

        list_index = 0
        apps_seen = 0
        for i, p in enumerate(self.config.pinned_apps):
            if apps_seen >= new_index:
                break
            list_index = i + 1
            if p != SEPARATOR_TOKEN:
                apps_seen += 1

        self.config.pinned_apps.insert(list_index, self.config.pinned_apps.pop(old))
        self._persist()

        self._animate_reorder()

    def _animate_reorder(self):
        """Smoothly animate icon positions after reordering."""
        old_positions = {}
        for icon in self.pinned_icons:
            if hasattr(icon, "app_entry"):
                old_positions[icon] = icon.pos()

        self._rebuild()

        animations = QParallelAnimationGroup(self)
        for icon in self.pinned_icons:
            if icon in old_positions and hasattr(icon, "app_entry"):
                old_pos = old_positions[icon]
                new_pos = icon.pos()
                if old_pos != new_pos:
                    anim = QPropertyAnimation(icon, b"pos")
                    anim.setDuration(250)
                    anim.setStartValue(old_pos)
                    anim.setEndValue(new_pos)
                    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
                    animations.addAnimation(anim)

        if animations.animationCount() > 0:
            animations.start()

        self.update()
