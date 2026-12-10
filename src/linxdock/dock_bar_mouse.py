"""Mouse event handling and icon hit-testing for DockBar.

Extracted from dock_bar.py to keep that file within the 500-line budget.
``DockBarMouseEvents`` is a mixin providing mouse event handlers and
``_icon_at()`` for hit-testing.

Expects the following on ``self``:
    config, pinned_icons, running_icons, trash_icon, panel_y_offset
    _scales, _base
    _icon_slots(), _compute_layout(), _panel_left()
    _apply_zoom(), _reset_zoom()
"""

import logging

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QCursor

from .app_icon import AppIcon
from .dock_bar_layout import SeparatorIcon
from .folder_icon import FolderIcon, HomeDirFolderIcon
from .trash_icon import TrashIcon

logger = logging.getLogger(__name__)


class DockBarMouseEvents:
    """Mixin providing mouse event handling and icon hit-testing for DockBar."""

    # ------------------------------------------------------------------ #
    #  Icon hover callbacks (called by AppIcon / FolderIcon)
    # ------------------------------------------------------------------ #

    def handle_icon_hover(self, icon) -> None:
        """An icon widget was hovered — apply zoom at the cursor position."""
        self._apply_zoom(QCursor.pos().x())

    def handle_icon_leave(self, icon) -> None:
        """An icon widget was left — reset zoom only when cursor truly exits the panel.

        Moving directly from one icon to another triggers a leave on the first
        icon before the enter on the second, so we only reset if the cursor has
        genuinely left the panel area.
        """
        gp = QCursor.pos()
        lp = self.mapFromGlobal(gp)
        panel_w, _, _gsp, _pgsp, _rsm = self._compute_layout(self._scales)
        pl = self._panel_left(panel_w)
        py = self.panel_y_offset
        in_panel = pl <= lp.x() <= pl + panel_w and py <= lp.y() <= py + self.panel_h
        if in_panel:
            self._apply_zoom(gp.x())
        else:
            self._reset_zoom()

    # ------------------------------------------------------------------ #
    #  Qt mouse events
    # ------------------------------------------------------------------ #

    def mouseMoveEvent(self, event) -> None:
        gx = self.mapToGlobal(event.pos()).x()
        self._apply_zoom(gx)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        gp = QCursor.pos()
        lp = self.mapFromGlobal(gp)
        panel_w, _, _gsp, _pgsp, _rsm = self._compute_layout(self._scales)
        pl = self._panel_left(panel_w)
        py = self.panel_y_offset
        in_panel = pl <= lp.x() <= pl + panel_w and py <= lp.y() <= py + self.panel_h
        if not in_panel:
            self._reset_zoom()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        self._press_pos = event.pos()
        self._press_icon = self._icon_at(event.pos().x(), event.pos().y())
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        from .context_menu import create_dock_context_menu, create_icon_context_menu

        logger.debug(f"mouseReleaseEvent: button={event.button()} pos={event.pos()}")
        icon = self._icon_at(event.pos().x(), event.pos().y())
        logger.debug(f"mouseReleaseEvent: icon={icon}")

        if event.button() == Qt.MouseButton.LeftButton:
            logger.info(
                f"LEFT CLICK detected, icon={icon.__class__.__name__ if icon else None}"
            )
            if isinstance(icon, AppIcon):
                logger.info(
                    f"AppIcon clicked: {icon.app_entry.name}, running={icon.app_entry.is_running}, wids={icon.app_entry.window_ids}"
                )
                if icon.app_entry.is_running and icon.app_entry.window_ids:
                    icon.activate_or_minimize()
                elif not icon.app_entry.is_running and icon.app_entry.exec_cmd:
                    logger.info(f"Launching {icon.app_entry.name}")
                    icon.launch_app()
            elif isinstance(icon, (FolderIcon, HomeDirFolderIcon)):
                icon.toggle_popup()
            elif isinstance(icon, TrashIcon):
                icon.open_trash()

        elif event.button() == Qt.MouseButton.RightButton:
            if isinstance(icon, AppIcon):
                if (
                    self.config.right_click_raises
                    and icon.app_entry.is_running
                    and icon.app_entry.window_ids
                ):
                    from . import window_control

                    window_control.activate_window(icon.app_entry.window_ids[0])
                menu = create_icon_context_menu(icon, icon)
                if menu is not None:
                    menu.exec(event.globalPosition().toPoint())
            elif isinstance(icon, (FolderIcon, HomeDirFolderIcon)):
                icon.mouseReleaseEvent(event)
            elif isinstance(icon, TrashIcon):
                icon._show_context_menu(event.globalPosition().toPoint())
            else:
                menu = create_dock_context_menu(
                    self, self, event.globalPosition().toPoint()
                )
                if menu is not None:
                    menu.exec(event.globalPosition().toPoint())
        else:
            super().mouseReleaseEvent(event)

    # ------------------------------------------------------------------ #
    #  Hit-testing
    # ------------------------------------------------------------------ #

    def _icon_at(self, x: int, y: int | None = None):
        """Return the icon under widget coordinate (x, y), or None.

        Checks the trash icon first (it has its own placed geometry).
        """
        if (
            y is not None
            and self.trash_icon
            and self.trash_icon.geometry().contains(x, y)
        ):
            return self.trash_icon

        slots = self._icon_slots()
        if not slots:
            return None
        panel_w, centers, _ghost_slot_pos, _ghost_prev_slot_pos, real_slot_map = (
            self._compute_layout(self._scales)
        )
        pl = self._panel_left(panel_w)
        if x < pl or x > pl + panel_w:
            return None
        base = self._base
        best_icon = None
        best_dist = float("inf")

        slots_to_centers: dict[int, int] = {}
        for j, orig_i in enumerate(real_slot_map):
            if orig_i != -1:
                slots_to_centers[orig_i] = j

        for i, icon in enumerate(slots):
            if isinstance(icon, SeparatorIcon):
                continue
            if i not in slots_to_centers:
                continue
            ci = slots_to_centers[i]
            cx = pl + centers[ci]
            dist = abs(x - cx)
            if dist < best_dist and dist <= base // 2 + 8:
                best_dist = dist
                best_icon = icon
        return best_icon
