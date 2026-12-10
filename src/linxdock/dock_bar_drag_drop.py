"""Drag-and-drop event handling and ghost-slot animation for DockBar.

This module is an implementation detail of dock_bar.py.
``DockBarDragDrop`` is a mixin that provides:
  - dragEnterEvent / dragMoveEvent / dragLeaveEvent / dropEvent
  - _get_drop_index
  - _start_ghost / _update_ghost / _stop_ghost

Expects the following on ``self``:
    config, pinned_icons, running_icons, trash_icon
    insertion_index, _drag_left_dock_path, _active_reorder_path
    _ghost_index, _ghost_slot_width, _ghost_target_slot_width
    _ghost_alpha, _ghost_target_alpha, _ghost_pixmap
    _ghost_prev_index, _ghost_prev_slot_width
    _dragged_desktop_path, _anim_timer, _base, _scales
    _compute_layout(), _panel_left(), _icon_at()
    pin_app(), reorder_pinned_app()
"""

import logging

logger = logging.getLogger(__name__)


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
            if mime.hasFormat("application/x-linxdock-reorder"):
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
            idx = self._get_drop_index(event.position().toPoint().x())
            self.insertion_index = idx
            if ghost_pixmap is not None:
                self._start_ghost(ghost_pixmap, idx, dp)
        elif mime.hasUrls():
            event.acceptProposedAction()
            pos = event.position().toPoint()
            if self.trash_icon and self._icon_at(pos.x(), pos.y()) is self.trash_icon:
                self.trash_icon.drag_hover = True
                self.trash_icon.update()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if not (
            event.mimeData().hasFormat("application/x-linxdock-reorder")
            or event.mimeData().hasFormat("application/x-linxdock-pin")
            or event.mimeData().hasFormat("application/x-linxpad-desktop-path")
        ):
            if event.mimeData().hasUrls():
                event.acceptProposedAction()
                pos = event.position().toPoint()
                if self.trash_icon:
                    over_trash = self._icon_at(pos.x(), pos.y()) is self.trash_icon
                    if over_trash != self.trash_icon.drag_hover:
                        self.trash_icon.drag_hover = over_trash
                        self.trash_icon.update()
            else:
                event.ignore()
            return
        new_idx = self._get_drop_index(event.position().toPoint().x())
        if new_idx != self.insertion_index:
            self.insertion_index = new_idx
            self._update_ghost(new_idx)
        self.update()
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        if self._active_reorder_path is not None:
            self._drag_left_dock_path = self._active_reorder_path
            logger.info(
                f"dragLeaveEvent: pinned icon left dock, candidate for unpin: {self._active_reorder_path}"
            )
            self._active_reorder_path = None
        self.insertion_index = None
        self._stop_ghost()
        if self.trash_icon and self.trash_icon.drag_hover:
            self.trash_icon.drag_hover = False
            self.trash_icon.update()
        self.update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self._drag_left_dock_path = None
        self._active_reorder_path = None
        mime = event.mimeData()
        if mime.hasFormat("application/x-linxdock-reorder"):
            dp = bytes(mime.data("application/x-linxdock-reorder")).decode("utf-8")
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
        elif mime.hasUrls():
            pos = event.position().toPoint()
            target = self._icon_at(pos.x(), pos.y())
            if target is self.trash_icon and self.trash_icon is not None:
                paths = [url.toLocalFile() for url in mime.urls() if url.isLocalFile()]
                if paths:
                    self.trash_icon.move_files_to_trash(paths)
                event.acceptProposedAction()
            else:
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

    def _get_drop_index(self, widget_x: int) -> int:
        """Pinned-app insertion index for a drop at widget_x.

        Computed against the base layout (no ghost slots) so hit zones stay
        stable regardless of animated slot widths.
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

        pl = self._panel_left(panel_w)
        idx = 0
        for i, icon in enumerate(self.pinned_icons):
            if i < len(centers) and widget_x <= pl + centers[i]:
                break
            if hasattr(icon, "app_entry"):
                idx += 1
        else:
            idx = sum(1 for ic in self.pinned_icons if hasattr(ic, "app_entry"))
        return idx

    # ------------------------------------------------------------------ #
    #  Ghost drag-placeholder helpers
    # ------------------------------------------------------------------ #

    def _start_ghost(
        self, pixmap, insertion_index: int, dragged_path: str | None = None
    ):
        """Begin the macOS-style ghost: open a slot at insertion_index."""
        self._ghost_pixmap = pixmap
        self._ghost_index = insertion_index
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
        self._ghost_prev_index = self._ghost_index
        self._ghost_prev_slot_width = self._ghost_slot_width
        self._ghost_index = insertion_index
        self._ghost_slot_width = 0.0
        self._ghost_target_slot_width = float(self._base)
        if not self._anim_timer.isActive():
            self._anim_timer.start()

    def _stop_ghost(self):
        """Animate the ghost slot closed, then remove it."""
        self._ghost_target_slot_width = 0.0
        self._ghost_target_alpha = 0.0
        self._ghost_prev_slot_width = 0.0
        self._ghost_prev_index = -1
        self._dragged_desktop_path = None
        if not self._anim_timer.isActive():
            self._anim_timer.start()
