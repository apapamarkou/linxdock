"""Drag-and-drop event handling and ghost-slot animation for DockBar.

This module is an implementation detail of dock_bar.py.
``DockBarDragDrop`` is a mixin that provides:
  - dragEnterEvent / dragMoveEvent / dragLeaveEvent / dropEvent
  - _get_drop_index / _get_folder_drop_index
  - _start_ghost / _update_ghost / _stop_ghost

Expects the following on ``self``:
    config, pinned_icons, running_icons, trash_icon, home_folder_icons
    insertion_index, _drag_left_dock_path, _active_reorder_path
    _ghost_index, _ghost_slot_width, _ghost_target_slot_width
    _ghost_alpha, _ghost_target_alpha, _ghost_pixmap
    _ghost_prev_index, _ghost_prev_slot_width
    _dragged_desktop_path, _anim_timer, _base, _scales
    _compute_layout(), _panel_left(), _icon_at()
    pin_app(), reorder_pinned_app(), reorder_home_folder()
"""

import logging
from dataclasses import dataclass
from typing import Literal

logger = logging.getLogger(__name__)

_GHOST_KINDS = ("pinned", "folder")


_EXTERNAL_DIR_GHOST = "home:\0external"


@dataclass(frozen=True)
class DropTarget:
    """Classification of a drag cursor position."""

    kind: Literal["pinned", "folder", "trash", "folder_icon", "app_icon", "none"]
    index: int | None = None


class DockBarDragDrop:
    """Mixin providing drag-and-drop handling and ghost animation for DockBar."""

    # ------------------------------------------------------------------ #
    #  Drag & drop events
    # ------------------------------------------------------------------ #

    def dragEnterEvent(self, event):
        mime = event.mimeData()
        if (
            mime.hasFormat("application/x-linxdock-reorder")
            or mime.hasFormat("application/x-linxdock-pin")
            or mime.hasFormat("application/x-linxpad-desktop-path")
        ):
            event.acceptProposedAction()
            ghost_pixmap = None
            is_reorder = mime.hasFormat("application/x-linxdock-reorder")
            if is_reorder:
                dp = bytes(mime.data("application/x-linxdock-reorder")).decode("utf-8")
                self._active_reorder_path = dp
                for icon in self.pinned_icons:
                    if hasattr(icon, "app_entry") and icon.app_entry.desktop_path == dp:
                        ghost_pixmap = icon._pixmap
                        break
            elif mime.hasFormat("application/x-linxdock-pin"):
                dp = bytes(mime.data("application/x-linxdock-pin")).decode("utf-8")
                for icon in self.running_icons:
                    if hasattr(icon, "app_entry") and icon.app_entry.desktop_path == dp:
                        ghost_pixmap = icon._pixmap
                        break
            elif mime.hasFormat("application/x-linxpad-desktop-path"):
                dp = bytes(mime.data("application/x-linxpad-desktop-path")).decode(
                    "utf-8"
                )
                for icon in self.pinned_icons + self.running_icons:
                    if hasattr(icon, "app_entry") and icon.app_entry.desktop_path == dp:
                        ghost_pixmap = icon._pixmap
                        break
                if ghost_pixmap is None:
                    from PyQt6.QtCore import QSize

                    from .desktop_entry import parse_desktop_file
                    from .icon_theme import get_icon

                    entry = parse_desktop_file(dp)
                    if entry:
                        ghost_pixmap = get_icon(
                            entry.icon_name, self.config.icon_size
                        ).pixmap(QSize(self.config.icon_size, self.config.icon_size))
            idx = self._get_drop_index(
                event.position().toPoint().x(), is_reorder=is_reorder
            )
            self.insertion_index = idx
            if ghost_pixmap is not None:
                self._start_ghost(ghost_pixmap, idx, dp)
                self._last_target = DropTarget("pinned", idx)
        elif mime.hasFormat("application/x-linxdock-folder"):
            # Folder reorder drag
            payload = bytes(mime.data("application/x-linxdock-folder")).decode("utf-8")
            self._active_reorder_path = payload
            idx = self._get_folder_drop_index(event.position().toPoint().x(), payload)
            self.insertion_index = idx
            ghost_pixmap = self._folder_pixmap_for_payload(payload)
            if ghost_pixmap is not None and idx >= 0:
                self._start_ghost(ghost_pixmap, idx, payload)
                self._last_target = DropTarget("folder", idx)
            event.acceptProposedAction()
        elif mime.hasUrls():
            event.acceptProposedAction()
            pos = event.position().toPoint()
            self._drag_ghost_pixmap = None
            self._drag_ghost_path = None
            url_kind = self._url_mime_kind(mime)
            if url_kind == "uri_dir":
                target = self.classify_drop(pos.x(), pos.y(), "uri_dir")
                self._drag_ghost_pixmap = self._dir_ghost_pixmap()
                self._drag_ghost_path = _EXTERNAL_DIR_GHOST
                if target.kind == "folder" and self._drag_ghost_pixmap is not None:
                    self.insertion_index = target.index
                    self._start_ghost(
                        self._drag_ghost_pixmap, target.index, _EXTERNAL_DIR_GHOST
                    )
                    self._last_target = target
            elif url_kind == "uri_desktop":
                target = self.classify_drop(pos.x(), pos.y(), "uri_desktop")
                self._drag_ghost_pixmap = self._desktop_ghost_pixmap(mime)
                if target.kind == "pinned" and self._drag_ghost_pixmap is not None:
                    self.insertion_index = target.index
                    self._start_ghost(self._drag_ghost_pixmap, target.index)
                    self._last_target = target
            if self.trash_icon and self._icon_at(pos.x(), pos.y()) is self.trash_icon:
                self.trash_icon.drag_hover = True
                self.trash_icon.update()
            else:
                # Update hover state on home-folder icons for uri-list drags
                from .folder_icon import HomeDirFolderIcon

                child = self.childAt(pos)
                if isinstance(child, HomeDirFolderIcon):
                    child.drag_hover = True
                    self.update()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if not (
            event.mimeData().hasFormat("application/x-linxdock-reorder")
            or event.mimeData().hasFormat("application/x-linxdock-pin")
            or event.mimeData().hasFormat("application/x-linxpad-desktop-path")
            or event.mimeData().hasFormat("application/x-linxdock-folder")
        ):
            if event.mimeData().hasUrls():
                event.acceptProposedAction()
                pos = event.position().toPoint()
                from .folder_icon import HomeDirFolderIcon

                url_kind = self._url_mime_kind(event.mimeData())
                if url_kind in ("uri_dir", "uri_desktop"):
                    self._apply_target(self.classify_drop(pos.x(), pos.y(), url_kind))
                child = self.childAt(pos)
                # Update trash hover
                if self.trash_icon:
                    over_trash = self._icon_at(pos.x(), pos.y()) is self.trash_icon
                    if over_trash != self.trash_icon.drag_hover:
                        self.trash_icon.drag_hover = over_trash
                        self.trash_icon.update()
                # Update home-folder icon hover
                if isinstance(child, HomeDirFolderIcon):
                    if not child.drag_hover:
                        child.drag_hover = True
                        self.update()
                else:
                    # Clear any folder hover when cursor moves off
                    for ic in getattr(self, "home_folder_icons", []):
                        if isinstance(ic, HomeDirFolderIcon) and ic.drag_hover:
                            ic.drag_hover = False
                            self.update()
            else:
                event.ignore()
            return
        mime = event.mimeData()
        pos = event.position().toPoint()
        payload = ""
        if mime.hasFormat("application/x-linxdock-folder"):
            kind = "folder"
            payload = bytes(mime.data("application/x-linxdock-folder")).decode("utf-8")
        elif mime.hasFormat("application/x-linxdock-reorder"):
            kind = "reorder"
        elif mime.hasFormat("application/x-linxdock-pin"):
            kind = "pin"
        else:
            kind = "desktop_path"
        target = self.classify_drop(pos.x(), pos.y(), kind, payload)
        self._apply_target(target)
        # Req 3.3: trash-delete visual state only when cursor is over TrashIcon.
        if self.trash_icon:
            over_trash = target.kind == "trash"
            if over_trash != self.trash_icon.drag_hover:
                self.trash_icon.drag_hover = over_trash
                self.trash_icon.update()
        self.update()
        if target.kind == "none":
            event.ignore()
        else:
            event.acceptProposedAction()

    def _apply_target(self, target: DropTarget):
        """Open/slide/close the ghost when the classified target changes."""
        prev = getattr(self, "_last_target", None)
        if target == prev:
            return
        prev_ghost = prev is not None and prev.kind in _GHOST_KINDS
        if target.kind in _GHOST_KINDS:
            self.insertion_index = target.index
            if prev_ghost:
                self._update_ghost(target.index)
            elif getattr(self, "_drag_ghost_pixmap", None) is not None:
                self._start_ghost(
                    self._drag_ghost_pixmap,
                    target.index,
                    self._drag_ghost_path,
                )
        elif prev_ghost:
            self._stop_ghost()
        self._last_target = target

    @staticmethod
    def _url_mime_kind(mime) -> str:
        """Return "uri_dir" (all local directories), "uri_desktop" (all local
        ``.desktop`` files) or "uri_other"."""
        import os

        urls = mime.urls()
        if urls and all(
            u.isLocalFile()
            and u.toLocalFile().endswith(".desktop")
            and os.path.isfile(u.toLocalFile())
            for u in urls
        ):
            return "uri_desktop"
        if urls and all(
            u.isLocalFile() and os.path.isdir(u.toLocalFile()) for u in urls
        ):
            return "uri_dir"
        return "uri_other"

    def _desktop_ghost_pixmap(self, mime):
        """Pixmap for the ghost of a dragged ``.desktop`` file, or None."""
        from PyQt6.QtCore import QSize

        from .desktop_entry import parse_desktop_file
        from .icon_theme import get_icon

        size = self.config.icon_size
        for url in mime.urls():
            entry = parse_desktop_file(url.toLocalFile())
            if entry:
                pm = get_icon(entry.icon_name, size).pixmap(QSize(size, size))
                return None if pm.isNull() else pm
        return None

    def _dir_ghost_pixmap(self):
        """Pixmap for the ghost of a dragged directory, or None."""
        from PyQt6.QtCore import QSize

        from .icon_theme import get_icon

        size = self.config.icon_size
        pm = get_icon("folder", size).pixmap(QSize(size, size))
        return None if pm.isNull() else pm

    def classify_drop(
        self, x: int, y: int, mime_kind: str, payload: str = ""
    ) -> DropTarget:
        """Classify the cursor position as a valid drop target or "none"."""
        from .folder_icon import HomeDirFolderIcon

        over = self._icon_at(x, y)
        over_trash = self.trash_icon is not None and over is self.trash_icon
        if self.trash_icon is not None:
            # Hysteresis: the trash icon shifts when the ghost slot opens or
            # closes. Enter only deep inside it, leave only well outside it.
            prev = getattr(self, "_last_target", None)
            g = self._stable_trash_rect()
            if prev is not None and prev.kind == "trash":
                m = int(self._base)
                over_trash = g.adjusted(-m, -m, m, m).contains(x, y)
            else:
                m = g.width() // 4
                over_trash = g.adjusted(m, m, -m, -m).contains(x, y)
        if mime_kind == "folder":
            idx = self._get_folder_drop_index(x, payload)
            return DropTarget("folder", idx) if idx >= 0 else DropTarget("none")
        if mime_kind in ("uri_dir", "uri_desktop", "uri_other"):
            if over_trash:
                return DropTarget("trash")
            if isinstance(over, HomeDirFolderIcon):
                return DropTarget("folder_icon")
            if mime_kind == "uri_desktop":
                panel_w = self._compute_layout(self._scales)[0]
                pl = self._panel_left(panel_w)
                if x < pl or x > pl + panel_w:
                    return DropTarget("none")
                return DropTarget("pinned", self._get_drop_index(x))
            if mime_kind == "uri_dir":
                idx = self._get_uri_dir_drop_index(x)
                return DropTarget("folder", idx) if idx >= 0 else DropTarget("none")
            if over is not None and hasattr(over, "app_entry"):
                return DropTarget("app_icon")
            return DropTarget("none")
        if mime_kind == "reorder" and over_trash:
            return DropTarget("trash")
        if over_trash:
            return DropTarget("none")
        panel_w = self._compute_layout(self._scales)[0]
        pl = self._panel_left(panel_w)
        if x < pl or x > pl + panel_w:
            return DropTarget("none")
        return DropTarget(
            "pinned", self._get_drop_index(x, is_reorder=mime_kind == "reorder")
        )

    def dragLeaveEvent(self, event):
        if self._active_reorder_path is not None:
            self._drag_left_dock_path = self._active_reorder_path
            logger.info(
                f"dragLeaveEvent: pinned icon left dock, candidate for unpin: {self._active_reorder_path}"
            )
            self._active_reorder_path = None
        self.insertion_index = None
        self._schedule_ghost_stop()
        if self.trash_icon and self.trash_icon.drag_hover:
            self.trash_icon.drag_hover = False
            self.trash_icon.update()
        # Clear home-folder icon hover states on leave
        from .folder_icon import HomeDirFolderIcon

        for ic in getattr(self, "home_folder_icons", []):
            if isinstance(ic, HomeDirFolderIcon) and ic.drag_hover:
                ic.drag_hover = False
                self.update()
        self.update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self._drag_left_dock_path = None
        self._active_reorder_path = None
        mime = event.mimeData()
        if mime.hasFormat("application/x-linxdock-reorder"):
            dp = bytes(mime.data("application/x-linxdock-reorder")).decode("utf-8")
            pos = event.position().toPoint()
            if self.trash_icon is not None and (
                getattr(self, "_last_target", None) == DropTarget("trash")
                or self._icon_at(pos.x(), pos.y()) is self.trash_icon
            ):
                self.unpin_app(dp)
            else:
                self.reorder_pinned_app(dp, self.insertion_index)
            event.acceptProposedAction()
        elif mime.hasFormat("application/x-linxdock-pin"):
            dp = bytes(mime.data("application/x-linxdock-pin")).decode("utf-8")
            self.pin_app(dp, self.insertion_index)
            event.acceptProposedAction()
        elif mime.hasFormat("application/x-linxpad-desktop-path"):
            dp = bytes(mime.data("application/x-linxpad-desktop-path")).decode("utf-8")
            self.pin_app(dp, self.insertion_index)
            event.acceptProposedAction()
        elif mime.hasFormat("application/x-linxdock-folder"):
            payload = bytes(mime.data("application/x-linxdock-folder")).decode("utf-8")
            # -1 insertion_index means the cursor was outside the Folder_Zone
            if self.insertion_index is not None and self.insertion_index >= 0:
                if payload.startswith("home:"):
                    folder_path = payload[len("home:") :]
                    self.reorder_home_folder(folder_path, self.insertion_index)
            event.acceptProposedAction()
        elif mime.hasUrls():
            pos = event.position().toPoint()
            target = self._icon_at(pos.x(), pos.y())
            if target is self.trash_icon and self.trash_icon is not None:
                paths = [url.toLocalFile() for url in mime.urls() if url.isLocalFile()]
                if paths:
                    self.trash_icon.move_files_to_trash(paths)
                event.acceptProposedAction()
            elif (
                self._url_mime_kind(mime) == "uri_dir"
                and (t := self.classify_drop(pos.x(), pos.y(), "uri_dir")).kind
                == "folder"
            ):
                idx = t.index
                for url in mime.urls():
                    path = url.toLocalFile()
                    if path in self.config.pinned_home_folders:
                        continue
                    self.add_home_folder(path, idx)
                    idx += 1
                event.acceptProposedAction()
            elif (
                self._url_mime_kind(mime) == "uri_desktop"
                and (t := self.classify_drop(pos.x(), pos.y(), "uri_desktop")).kind
                == "pinned"
            ):
                idx = t.index
                for url in mime.urls():
                    path = url.toLocalFile()
                    if path in self.config.pinned_apps:
                        continue
                    before = len(self.config.pinned_apps)
                    self.pin_app(path, idx)
                    if len(self.config.pinned_apps) > before:
                        idx += 1
                event.acceptProposedAction()
            else:
                # Route to the child widget under the cursor (AppIcon, HomeDirFolderIcon…).
                # AppIcon.dropEvent handles external uri-list file drops (Req 6.4).
                child = self.childAt(pos)
                if child is not None and hasattr(child, "dropEvent"):
                    child.dropEvent(event)
                else:
                    event.ignore()
        else:
            event.ignore()
        self.insertion_index = None
        self._stop_ghost()
        self.update()

    # ------------------------------------------------------------------ #
    #  Drop index computation
    # ------------------------------------------------------------------ #

    def _stable_trash_rect(self):
        """Trash rect computed with the ghost slot closed, so it does not move
        while the ghost opens/closes (which would feed back into hit-testing)."""
        from PyQt6.QtCore import QRect

        saved = (
            self._ghost_slot_width,
            self._ghost_prev_slot_width,
            self._dragged_desktop_path,
        )
        self._ghost_slot_width = 0.0
        self._ghost_prev_slot_width = 0.0
        self._dragged_desktop_path = None
        try:
            panel_w = self._compute_layout(self._scales)[0]
        finally:
            (
                self._ghost_slot_width,
                self._ghost_prev_slot_width,
                self._dragged_desktop_path,
            ) = saved
        pl = self._panel_left(panel_w)
        base = self._base
        return QRect(
            pl + panel_w - self._pad - base, self.panel_y_offset + self._pad, base, base
        )

    def _get_drop_index(self, widget_x: int, is_reorder: bool = False) -> int:
        """Pinned-app insertion index for a drop at widget_x.

        Computed against the base layout (no ghost slots) so hit zones stay
        stable regardless of animated slot widths.

        When ``is_reorder`` is True (dragging a pinned App_Icon to reorder),
        the returned index is clamped to [0, pinned_app_count] so the ghost
        slot never appears inside the Folder_Zone or beyond.
        """
        saved_w = self._ghost_slot_width
        saved_prev_w = self._ghost_prev_slot_width
        saved_path = self._dragged_desktop_path
        self._ghost_slot_width = 0.0
        self._ghost_prev_slot_width = 0.0
        self._dragged_desktop_path = None
        panel_w, centers, _gsp, _pgsp, _rsm = self._compute_layout(self._scales)
        self._ghost_slot_width = saved_w
        self._ghost_prev_slot_width = saved_prev_w
        self._dragged_desktop_path = saved_path

        # Count of pinned apps (icons with app_entry) — defines the Pinned_Zone.
        pinned_app_count = sum(
            1 for ic in self.pinned_icons if hasattr(ic, "app_entry")
        )

        pl = self._panel_left(panel_w)
        idx = 0
        for i, icon in enumerate(self.pinned_icons):
            if i < len(centers) and widget_x <= pl + centers[i]:
                break
            if hasattr(icon, "app_entry"):
                idx += 1
        else:
            idx = pinned_app_count

        # Clamp to Pinned_Zone for reorder drags (Req 3.1, 3.2).
        if is_reorder:
            idx = min(idx, pinned_app_count)

        return idx

    # ------------------------------------------------------------------ #
    #  Folder-reorder index computation
    # ------------------------------------------------------------------ #

    def _get_folder_drop_index(self, widget_x: int, payload: str) -> int:
        """Return a Folder_Zone–clamped insertion index for a home-folder drag.

        The Folder_Zone spans all HomeDirFolderIcon slots within ``_icon_slots()``.
        Slots outside that zone return -1 to signal "outside zone".
        """
        from .folder_icon import HomeDirFolderIcon

        saved_w = self._ghost_slot_width
        saved_prev_w = self._ghost_prev_slot_width
        saved_path = self._dragged_desktop_path
        self._ghost_slot_width = 0.0
        self._ghost_prev_slot_width = 0.0
        self._dragged_desktop_path = None
        panel_w, centers, _gsp, _pgsp, _rsm = self._compute_layout(self._scales)
        self._ghost_slot_width = saved_w
        self._ghost_prev_slot_width = saved_prev_w
        self._dragged_desktop_path = saved_path

        pl = self._panel_left(panel_w)
        slots = self._icon_slots()

        # Find the range of home-folder slots in _icon_slots().
        folder_start_slot = None
        folder_end_slot = None
        for i, icon in enumerate(slots):
            if isinstance(icon, HomeDirFolderIcon):
                if folder_start_slot is None:
                    folder_start_slot = i
                folder_end_slot = i

        if folder_start_slot is None:
            # No folder zone — outside zone
            return -1

        # Count how many folder icons precede the cursor, clamped to zone.
        folder_count = sum(1 for icon in slots if isinstance(icon, HomeDirFolderIcon))

        idx = 0
        for slot_i in range(folder_start_slot, folder_end_slot + 1):
            if slot_i >= len(centers):
                break
            if widget_x <= pl + centers[slot_i]:
                break
            if isinstance(slots[slot_i], HomeDirFolderIcon):
                idx += 1
        else:
            idx = folder_count

        # Clamp to [0, folder_count] — that is within the Folder_Zone.
        idx = max(0, min(idx, folder_count))

        # Check whether the cursor is actually within the Folder_Zone.
        # Zone spans from left edge of first folder slot to right edge of last.
        first_center = pl + (
            centers[folder_start_slot] if folder_start_slot < len(centers) else 0
        )
        last_center = pl + (
            centers[folder_end_slot] if folder_end_slot < len(centers) else 0
        )
        half = self._base // 2
        if widget_x < first_center - half or widget_x > last_center + half:
            return -1

        return idx

    def _get_uri_dir_drop_index(self, x: int) -> int:
        """Folder index for a directory dragged in from outside the dock.

        Inside the folder zone this matches ``_get_folder_drop_index``. Elsewhere
        over the panel it snaps to the nearest end of the folder zone (index 0
        when there are no folders yet). Outside the panel it returns -1.
        """
        from .folder_icon import HomeDirFolderIcon

        idx = self._get_folder_drop_index(x, "")
        if idx >= 0:
            return idx
        panel_w = self._compute_layout(self._scales)[0]
        pl = self._panel_left(panel_w)
        if x < pl or x > pl + panel_w:
            return -1
        slots = self._icon_slots()
        folder_count = sum(1 for ic in slots if isinstance(ic, HomeDirFolderIcon))
        first = next(
            (i for i, ic in enumerate(slots) if isinstance(ic, HomeDirFolderIcon)),
            None,
        )
        if first is None:
            return 0
        centers = self._compute_layout(self._scales)[1]
        if first < len(centers) and x < pl + centers[first]:
            return 0
        return folder_count

    def _folder_pixmap_for_payload(self, payload: str):
        """Return the QPixmap for the home-folder being dragged, or None."""
        from .folder_icon import HomeDirFolderIcon

        if payload.startswith("home:"):
            path = payload[len("home:") :]
            for icon in self.home_folder_icons:
                if isinstance(icon, HomeDirFolderIcon) and icon.folder_path == path:
                    return icon._pixmap
        return None

    # ------------------------------------------------------------------ #
    #  Ghost drag-placeholder helpers
    # ------------------------------------------------------------------ #

    def _start_ghost(
        self, pixmap, insertion_index: int | None, dragged_path: str | None = None
    ):
        """Begin the macOS-style ghost: open a slot at insertion_index."""
        pending = getattr(self, "_ghost_stop_timer", None)
        if pending is not None and pending.isActive():
            pending.stop()
            # Spurious leave/enter (cursor crossed a child widget): keep the
            # existing ghost instead of closing and reopening it.
            if (
                self._ghost_target_alpha > 0.0
                and self._dragged_desktop_path == dragged_path
                and getattr(self, "_last_target", None) is not None
            ):
                if insertion_index is not None:
                    self._update_ghost(insertion_index)
                return
            self._stop_ghost()
        self._ghost_pixmap = pixmap
        self._drag_ghost_pixmap = pixmap
        self._drag_ghost_path = dragged_path
        self._ghost_index = insertion_index if insertion_index is not None else 0
        self._ghost_slot_width = 0.0
        self._ghost_target_slot_width = float(self._base)
        self._ghost_alpha = 0.0
        self._ghost_target_alpha = 1.0
        self._ghost_prev_index = -1
        self._ghost_prev_slot_width = 0.0
        self._dragged_desktop_path = dragged_path
        if not self._anim_timer.isActive():
            self._anim_timer.start()

    def _update_ghost(self, insertion_index: int):
        """Move the ghost slot to a new index with an animated slide transition."""
        if insertion_index == self._ghost_index:
            return
        if insertion_index is None or insertion_index < 0:
            return
        self._ghost_prev_index = self._ghost_index
        self._ghost_prev_slot_width = self._ghost_slot_width
        self._ghost_index = insertion_index
        self._ghost_slot_width = 0.0
        self._ghost_target_slot_width = float(self._base)
        if not self._anim_timer.isActive():
            self._anim_timer.start()

    def _schedule_ghost_stop(self):
        """Defer closing the ghost so a leave immediately followed by an enter is a no-op."""
        from PyQt6.QtCore import QTimer

        t = getattr(self, "_ghost_stop_timer", None)
        if t is None:
            t = QTimer(self)
            t.setSingleShot(True)
            t.timeout.connect(self._stop_ghost)
            self._ghost_stop_timer = t
        t.start(80)

    def _stop_ghost(self):
        """Animate the ghost slot closed, then remove it."""
        t = getattr(self, "_ghost_stop_timer", None)
        if t is not None:
            t.stop()
        self._ghost_target_slot_width = 0.0
        self._ghost_target_alpha = 0.0
        self._ghost_prev_slot_width = 0.0
        self._ghost_prev_index = -1
        self._dragged_desktop_path = None
        self._last_target = None
        if not self._anim_timer.isActive():
            self._anim_timer.start()
