"""Dock bar widget — full-width transparent canvas, panel drawn centred."""

import logging

from PyQt6.QtCore import QEasingCurve, QRect, QSize, Qt, QTimer
from PyQt6.QtGui import QBrush, QColor, QCursor, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from .animations import compute_zoom_scale
from .app_icon import AppIcon
from .config import DockConfig
from .context_menu import create_dock_context_menu
from .desktop_entry import parse_desktop_file
from .folder_icon import FolderIcon, HomeDirFolderIcon
from .trash_icon import TrashIcon

logger = logging.getLogger(__name__)

# Zoom animation: interpolate toward target at this rate per frame (0-1)
_ZOOM_LERP = 0.25
_FPS = 60

# Marker stored in config.pinned_apps to represent a separator slot
SEPARATOR_TOKEN = "::separator::"


class SeparatorIcon(QWidget):
    """Thin visual separator between pinned icons (painted by DockBar)."""

    def __init__(self):
        super().__init__()
        self.setObjectName("SeparatorIcon")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setMouseTracking(True)

    def paintEvent(self, event):
        pass


class DockBar(QWidget):
    """Full-width transparent widget. Panel + icons drawn manually."""

    def __init__(self, parent, config: DockConfig):
        super().__init__(parent)
        self.config = config
        self.setObjectName("DockBar")
        self.pinned_icons: list = []
        self.running_icons: list = []
        self.trash_icon: TrashIcon | None = None
        self.home_folder_icons: list = []

        # panel_y_offset: set by DockWindow.position_dock — y where panel top sits
        self.panel_y_offset: int = 0

        self.insertion_index = None
        self.setAcceptDrops(True)
        self.setMouseTracking(True)

        # Ghost placeholder for drag-reorder.
        # Instead of drawing a cursor line, we inject a virtual slot into the
        # layout so the real icons physically slide apart to make room — macOS style.
        #
        # _ghost_index             – where the phantom slot sits in pinned-app-slot space
        # _ghost_slot_width        – current animated width of that phantom slot (0 → base)
        # _ghost_target_slot_width – target we're interpolating toward
        # _ghost_pixmap            – the dragged icon's image (None when no drag active)
        # _ghost_alpha             – opacity of the ghost icon drawn inside the slot
        # _dragged_desktop_path    – desktop_path of the icon being dragged
        #                           (its slot is excluded from layout during drag)
        #
        # When the ghost moves to a new index, the old slot closes while the new
        # one opens — producing a smooth slide transition:
        # _ghost_prev_index        – previous ghost index (closing slot)
        # _ghost_prev_slot_width   – current width of the closing slot
        self._ghost_pixmap = None
        self._ghost_index: int = 0
        self._ghost_slot_width: float = 0.0
        self._ghost_target_slot_width: float = 0.0
        self._ghost_alpha: float = 0.0
        self._ghost_target_alpha: float = 0.0
        self._dragged_desktop_path: str | None = None
        self._ghost_prev_index: int = -1
        self._ghost_prev_slot_width: float = 0.0

        # Desktop path of a pinned icon whose drag just left the dock surface.
        # Set by dragLeaveEvent, cleared by dropEvent (drop landed inside dock).
        # AppIcon reads this after drag.exec() to decide whether to unpin.
        self._drag_left_dock_path: str | None = None
        # Desktop path currently being dragged (set in dragEnterEvent where MIME
        # data is available; read in dragLeaveEvent which has no mimeData).
        self._active_reorder_path: str | None = None

        # Cached auto-separator widgets (reused across _icon_slots() calls to
        # avoid leaking QWidget children on every layout computation).
        self._sep_pinned_running: SeparatorIcon | None = None
        self._sep_apps_home: SeparatorIcon | None = None

        # Cache for the last known running-app dict (restored after _rebuild)
        self._last_running: dict = {}

        # First running-apps update reflects apps already running before the
        # dock started — they should not bounce.
        self._suppress_bounce = True

        # Current and target scales per icon slot (index matches _icon_slots())
        self._scales: list[float] = []
        self._target_scales: list[float] = []

        # 60fps animation timer
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(1000 // _FPS)
        self._anim_timer.timeout.connect(self._tick)

        self.load_icons()

    def _save_config(self) -> bool:
        """Save config, routing through DockWindow._save_config_internal() when
        available so that the _saving_config flag suppresses the reload loop.
        Falls back to the standalone save_config() when there is no DockWindow
        parent (e.g. unit tests).
        """
        from .dock_window import DockWindow

        p = self.parent()
        if isinstance(p, DockWindow):
            return p._save_config_internal(self.config)
        from .config import save_config

        return save_config(self.config)

    # ------------------------------------------------------------------ #
    #  Geometry helpers
    # ------------------------------------------------------------------ #

    @property
    def is_vertical(self) -> bool:
        """Check if dock is in vertical orientation."""
        return self.config.position in ("left", "right")

    @property
    def panel_h(self) -> int:
        return self.config.icon_size + self.config.appearance.padding * 2

    @property
    def zoom_overflow(self) -> int:
        return int(self.config.icon_size * (self.config.zoom_factor - 1.0)) + 8

    @property
    def _pad(self) -> int:
        return self.config.appearance.padding

    @property
    def _spacing(self) -> int:
        return self.config.appearance.icon_spacing

    @property
    def _base(self) -> int:
        return self.config.icon_size

    def _icon_slots(self) -> list:
        """Return list of all icons with auto-inserted separators between sections.

        The two auto-separator widgets are cached as instance fields so this
        method never allocates new QWidgets — avoiding the orphaned-child
        accumulation that caused increasing click latency.
        """
        slots = []

        # Pinned apps and folders
        pinned_items = [
            icon for icon in self.pinned_icons if not isinstance(icon, SeparatorIcon)
        ]
        if pinned_items:
            slots.extend(pinned_items)

        # Auto-separator between pinned and unpinned if both exist
        if pinned_items and self.running_icons:
            if self._sep_pinned_running is None:
                self._sep_pinned_running = SeparatorIcon()
                self._sep_pinned_running.setParent(self)
                self._sep_pinned_running.hide()
            slots.append(self._sep_pinned_running)

        # Unpinned running apps
        if self.running_icons:
            slots.extend(self.running_icons)

        # Auto-separator before home-directory folder section
        app_running = pinned_items or self.running_icons
        if app_running and self.home_folder_icons:
            if self._sep_apps_home is None:
                self._sep_apps_home = SeparatorIcon()
                self._sep_apps_home.setParent(self)
                self._sep_apps_home.hide()
            slots.append(self._sep_apps_home)

        # Home-directory folders
        if self.home_folder_icons:
            slots.extend(self.home_folder_icons)

        return slots

    def _all_icons(self) -> list:
        return self._icon_slots() + ([self.trash_icon] if self.trash_icon else [])

    # ------------------------------------------------------------------ #
    #  Panel width & icon positions (given scales)
    # ------------------------------------------------------------------ #

    def _slot_width(self, icon) -> int:
        """Width of an icon slot at scale 1.0."""
        if isinstance(icon, SeparatorIcon):
            return 12
        return self._base

    def _compute_layout(self, scales: list[float]) -> tuple:
        """
        Returns (panel_w, centers, ghost_slot_pos, ghost_prev_slot_pos, real_slot_map).
        panel_coords: x=0 is left edge of panel.

        During a drag:
        - The dragged icon's slot is excluded entirely (no empty gap at origin).
        - A phantom slot of _ghost_slot_width is injected at _ghost_index (counted
          over pinned-app slots, excluding the dragged one).
        - If the ghost index just changed, a second phantom slot
          (_ghost_prev_slot_width) is injected at _ghost_prev_index to animate the
          old gap closing simultaneously.

        real_slot_map[j] gives the original _icon_slots() index for slot j, or
        -1 when slot j is a ghost slot.
        """
        slots = self._icon_slots()
        base = self._base
        sp = self._spacing
        pad = self._pad

        # Build slot_widths excluding the dragged icon (fix A: no empty gap).
        slot_widths: list[int] = []
        real_slot_map: list[int] = []  # -1 for ghost slots
        for i, (icon, sc) in enumerate(zip(slots, scales)):
            is_dragged = (
                self._dragged_desktop_path is not None
                and hasattr(icon, "app_entry")
                and icon.app_entry.desktop_path == self._dragged_desktop_path
            )
            if is_dragged:
                continue
            slot_widths.append(max(1, int(self._slot_width(icon) * sc)))
            real_slot_map.append(i)

        def _find_insert_at(ghost_index: int) -> int:
            """Index in the current slot_widths/real_slot_map where a ghost at
            pinned-app-slot position ghost_index should be inserted.
            Skips existing ghost sentinel entries (-1) when counting pinned apps."""
            pinned_app_count = 0
            for j, orig_i in enumerate(real_slot_map):
                if orig_i == -1:
                    continue  # skip previously inserted ghost sentinels
                if pinned_app_count >= ghost_index:
                    return j
                orig_icon = slots[orig_i]
                if hasattr(orig_icon, "app_entry") and orig_icon in self.pinned_icons:
                    pinned_app_count += 1
            return len(slot_widths)

        ghost_slot_pos = -1
        ghost_prev_slot_pos = -1

        # Inject closing previous ghost slot first (fix B: animated transition).
        prev_w = int(self._ghost_prev_slot_width)
        if (
            prev_w > 0
            and self._ghost_prev_index >= 0
            and self._ghost_prev_index != self._ghost_index
        ):
            insert_at = _find_insert_at(self._ghost_prev_index)
            slot_widths.insert(insert_at, prev_w)
            real_slot_map.insert(insert_at, -1)
            ghost_prev_slot_pos = insert_at

        # Inject current ghost slot.
        ghost_w = int(self._ghost_slot_width)
        if ghost_w > 0:
            insert_at = _find_insert_at(self._ghost_index)
            slot_widths.insert(insert_at, ghost_w)
            real_slot_map.insert(insert_at, -1)
            ghost_slot_pos = insert_at

        icons_w = sum(slot_widths) + sp * max(len(slot_widths) - 1, 0)

        # Trash always base size, separated by a larger gap
        trash_gap = sp * 3
        trash_w = base
        panel_w = pad + icons_w + trash_gap + trash_w + pad

        # Centre x of each slot (in panel coords)
        centers: list[int] = []
        x = pad
        for w in slot_widths:
            centers.append(x + w // 2)
            x += w + sp

        return panel_w, centers, ghost_slot_pos, ghost_prev_slot_pos, real_slot_map

    def _compute_layout_vertical(self, scales: list[float]) -> tuple:
        """
        Vertical layout version. Returns (panel_h, centers, ghost_slot_pos, ghost_prev_slot_pos, real_slot_map).
        panel_coords: y=0 is top edge of panel.

        Similar logic to _compute_layout but operates in vertical dimension.
        """
        slots = self._icon_slots()
        base = self._base
        sp = self._spacing
        pad = self._pad

        # Build slot_heights excluding the dragged icon
        slot_heights: list[int] = []
        real_slot_map: list[int] = []
        for i, (icon, sc) in enumerate(zip(slots, scales)):
            is_dragged = (
                self._dragged_desktop_path is not None
                and hasattr(icon, "app_entry")
                and icon.app_entry.desktop_path == self._dragged_desktop_path
            )
            if is_dragged:
                continue
            slot_heights.append(max(1, int(self._slot_width(icon) * sc)))
            real_slot_map.append(i)

        def _find_insert_at(ghost_index: int) -> int:
            pinned_app_count = 0
            for j, orig_i in enumerate(real_slot_map):
                if orig_i == -1:
                    continue
                if pinned_app_count >= ghost_index:
                    return j
                orig_icon = slots[orig_i]
                if hasattr(orig_icon, "app_entry") and orig_icon in self.pinned_icons:
                    pinned_app_count += 1
            return len(slot_heights)

        ghost_slot_pos = -1
        ghost_prev_slot_pos = -1

        # Inject closing previous ghost slot
        prev_h = int(self._ghost_prev_slot_width)
        if (
            prev_h > 0
            and self._ghost_prev_index >= 0
            and self._ghost_prev_index != self._ghost_index
        ):
            insert_at = _find_insert_at(self._ghost_prev_index)
            slot_heights.insert(insert_at, prev_h)
            real_slot_map.insert(insert_at, -1)
            ghost_prev_slot_pos = insert_at

        # Inject current ghost slot
        ghost_h = int(self._ghost_slot_width)
        if ghost_h > 0:
            insert_at = _find_insert_at(self._ghost_index)
            slot_heights.insert(insert_at, ghost_h)
            real_slot_map.insert(insert_at, -1)
            ghost_slot_pos = insert_at

        icons_h = sum(slot_heights) + sp * max(len(slot_heights) - 1, 0)

        # Trash always base size, separated by a larger gap
        trash_gap = sp * 3
        trash_h = base
        panel_h = pad + icons_h + trash_gap + trash_h + pad

        # Centre y of each slot (in panel coords)
        centers: list[int] = []
        y = pad
        for h in slot_heights:
            centers.append(y + h // 2)
            y += h + sp

        return panel_h, centers, ghost_slot_pos, ghost_prev_slot_pos, real_slot_map

    def _panel_left(self, panel_w: int) -> int:
        """X position of panel left edge within the full-width widget."""
        return (self.width() - panel_w) // 2

    # ------------------------------------------------------------------ #
    #  Icon loading
    # ------------------------------------------------------------------ #

    def load_icons(self):
        for desktop_path in self.config.pinned_apps:
            # Skip separator tokens - they're now auto-inserted
            if desktop_path == SEPARATOR_TOKEN:
                continue
            app_entry = parse_desktop_file(desktop_path)
            if app_entry:
                app_entry.is_pinned = True
                icon = AppIcon(app_entry, self.config)
                icon.setParent(self)
                icon.hide()  # we paint them, don't show as widgets
                self.pinned_icons.append(icon)

        for folder_name, children in self.config.pinned_folders.items():
            fi = FolderIcon(folder_name, children, self.config)
            fi.setParent(self)
            fi.hide()
            self.pinned_icons.append(fi)

        for folder_path in self.config.pinned_home_folders:
            vtype = self.config.home_folder_views.get(folder_path, "grid")
            hfi = HomeDirFolderIcon(folder_path, self.config, view_type=vtype)
            hfi.setParent(self)
            hfi.hide()
            self.home_folder_icons.append(hfi)

        self.trash_icon = TrashIcon(self.config)
        self.trash_icon.setParent(self)
        self.trash_icon.hide()

        self._reset_scales()
        self._place_hit_widgets()

    def _reset_scales(self):
        n = len(self._icon_slots())
        self._scales = [1.0] * n
        self._target_scales = [1.0] * n

    # ------------------------------------------------------------------ #
    #  Hit-test widget placement (invisible, for mouse events)
    # ------------------------------------------------------------------ #

    def _place_hit_widgets(self):
        """Position icon widgets (shown but transparent) for hit-testing."""
        slots = self._icon_slots()
        panel_w, centers, _ghost_slot_pos, _ghost_prev_slot_pos, real_slot_map = (
            self._compute_layout(self._scales)
        )
        pl = self._panel_left(panel_w)
        py = self.panel_y_offset
        base = self._base
        pad = self._pad

        # real_slot_map[j] = original slots index (or -1 for ghost slots).
        # Build inverse: slots index → centers index.
        slots_to_centers: dict[int, int] = {}
        for j, orig_i in enumerate(real_slot_map):
            if orig_i != -1:
                slots_to_centers[orig_i] = j

        for i, icon in enumerate(slots):
            if i not in slots_to_centers:
                # This icon is being dragged; hide its hit-test widget.
                icon.hide()
                continue
            ci = slots_to_centers[i]
            cx = pl + centers[ci]
            icon.move(cx - base // 2, py + pad)
            icon.resize(base, base)
            icon.show()  # must be visible to receive mouse events

        if self.trash_icon:
            trash_x = pl + panel_w - pad - base
            self.trash_icon.move(trash_x, py + pad)
            self.trash_icon.resize(base, base)
            self.trash_icon.show()

    def refresh_layout(self):
        """Called after panel_y_offset / size is set by DockWindow."""
        self._reset_scales()
        self._place_hit_widgets()
        self.update()

    # ------------------------------------------------------------------ #
    #  Smooth zoom animation
    # ------------------------------------------------------------------ #

    def _set_target_scales(self, targets: list[float]):
        self._target_scales = targets
        if not self._anim_timer.isActive():
            self._anim_timer.start()

    def _tick(self):
        """Interpolate scales, ghost slot width, and ghost alpha each frame."""
        done = True
        for i in range(len(self._scales)):
            diff = self._target_scales[i] - self._scales[i]
            if abs(diff) > 0.005:
                self._scales[i] += diff * _ZOOM_LERP
                done = False
            else:
                self._scales[i] = self._target_scales[i]

        # Ghost slot width — drives the macOS-style "icons push apart" effect
        sw_diff = self._ghost_target_slot_width - self._ghost_slot_width
        if abs(sw_diff) > 0.5:
            self._ghost_slot_width += sw_diff * 0.15
            done = False
        else:
            self._ghost_slot_width = self._ghost_target_slot_width

        # Ghost icon opacity
        alpha_diff = self._ghost_target_alpha - self._ghost_alpha
        if abs(alpha_diff) > 0.01:
            self._ghost_alpha += alpha_diff * 0.15
            done = False
        else:
            self._ghost_alpha = self._ghost_target_alpha

        # Previous ghost slot closing (fix B: animated slide when index changes)
        if self._ghost_prev_slot_width > 0.5:
            self._ghost_prev_slot_width -= self._ghost_prev_slot_width * 0.15
            done = False
        else:
            self._ghost_prev_slot_width = 0.0
            self._ghost_prev_index = -1

        # When the main slot has fully closed, clear the pixmap
        if self._ghost_slot_width < 0.5 and self._ghost_target_slot_width == 0.0:
            self._ghost_pixmap = None
            self._ghost_slot_width = 0.0
            self._ghost_alpha = 0.0
            self._ghost_prev_slot_width = 0.0
            self._ghost_prev_index = -1

        self._place_hit_widgets()
        self.update()

        if done:
            self._anim_timer.stop()

    def _apply_zoom(self, cursor_x_global: int):
        """Compute target scales from global cursor x."""
        if not self.config.zoom_enabled:
            return
        slots = self._icon_slots()
        panel_w, centers, _ghost_slot_pos, _ghost_prev_slot_pos, real_slot_map = (
            self._compute_layout(self._scales)
        )
        pl = self._panel_left(panel_w)

        # cursor in panel coords
        cursor_panel_x = (
            cursor_x_global - self.mapToGlobal(self.rect().topLeft()).x() - pl
        )

        # Build inverse map: slots index → centers index (skipping dragged icon).
        slots_to_centers: dict[int, int] = {}
        for j, orig_i in enumerate(real_slot_map):
            if orig_i != -1:
                slots_to_centers[orig_i] = j

        targets = []
        for i, icon in enumerate(slots):
            if i not in slots_to_centers:
                # Dragged icon is excluded from layout; use last known scale.
                targets.append(self._scales[i] if i < len(self._scales) else 1.0)
                continue
            ci = slots_to_centers[i]
            cx = centers[ci]
            s = compute_zoom_scale(
                cursor_panel_x,
                cx,
                self.config.zoom_factor,
                self.config.zoom_range,
                self._spacing,
                self._base,
            )
            targets.append(s)
        self._set_target_scales(targets)

    def _reset_zoom(self):
        self._set_target_scales([1.0] * len(self._icon_slots()))

    # ------------------------------------------------------------------ #
    #  Mouse events
    # ------------------------------------------------------------------ #

    def handle_icon_hover(self, icon):
        """An icon widget was hovered — apply zoom at the cursor position."""
        self._apply_zoom(QCursor.pos().x())

    def handle_icon_leave(self, icon):
        """An icon widget was left — reset zoom only if cursor also left the panel.

        When the cursor moves directly from one icon to another the DockBar
        receives a leave from the first icon before the enter of the second one.
        Calling _apply_zoom at that in-between position causes a one-frame zoom
        glitch/reset.  Instead we re-apply zoom only when the cursor is still
        inside the panel (so zoom tracks smoothly), and reset only when it has
        truly exited.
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

    def mouseMoveEvent(self, event):
        gx = self.mapToGlobal(event.pos()).x()
        self._apply_zoom(gx)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        # Only reset zoom if cursor truly left the panel area (not just moved to a child widget)
        gp = QCursor.pos()
        lp = self.mapFromGlobal(gp)
        panel_w, _, _gsp, _pgsp, _rsm = self._compute_layout(self._scales)
        pl = self._panel_left(panel_w)
        py = self.panel_y_offset
        in_panel = pl <= lp.x() <= pl + panel_w and py <= lp.y() <= py + self.panel_h
        if not in_panel:
            self._reset_zoom()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        # Record press position for drag threshold (AppIcon reorder)
        self._press_pos = event.pos()
        self._press_icon = self._icon_at(event.pos().x(), event.pos().y())
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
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
                from .context_menu import create_icon_context_menu

                menu = create_icon_context_menu(icon, icon)
                if menu is not None:
                    menu.exec(event.globalPosition().toPoint())
            elif isinstance(icon, (FolderIcon, HomeDirFolderIcon)):
                icon.mouseReleaseEvent(event)
            elif isinstance(icon, TrashIcon):
                icon._show_context_menu(event.globalPosition().toPoint())
            else:
                menu = create_dock_context_menu(self, self)
                if menu is not None:
                    menu.exec(event.globalPosition().toPoint())
        else:
            super().mouseReleaseEvent(event)

    def _icon_at(self, x: int, y: int | None = None):
        """Return the icon slot under widget coordinate (x, y).

        When y is given, also checks the trash icon geometry.
        Returns an AppIcon, FolderIcon, TrashIcon, or None.
        """
        # Check trash first (it has its own placed geometry)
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

        # Build inverse map: slots index → centers index.
        slots_to_centers: dict[int, int] = {}
        for j, orig_i in enumerate(real_slot_map):
            if orig_i != -1:
                slots_to_centers[orig_i] = j

        for i, icon in enumerate(slots):
            if isinstance(icon, SeparatorIcon):
                continue
            if i not in slots_to_centers:
                continue  # dragged icon excluded from layout
            ci = slots_to_centers[i]
            cx = pl + centers[ci]
            dist = abs(x - cx)
            if dist < best_dist and dist <= base // 2 + 8:
                best_dist = dist
                best_icon = icon
        return best_icon

    # ------------------------------------------------------------------ #
    #  Paint
    # ------------------------------------------------------------------ #

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        slots = self._icon_slots()
        panel_w, centers, ghost_slot_pos, _ghost_prev_slot_pos, real_slot_map = (
            self._compute_layout(self._scales)
        )
        pl = self._panel_left(panel_w)
        py = self.panel_y_offset  # top of panel within widget
        base = self._base
        pad = self._pad

        # ---- Panel background ----
        panel_rect = QRect(pl, py, panel_w, self.panel_h)
        bg = QColor(self.config.appearance.background_color)
        bg.setAlpha(int(self.config.transparency * 220))
        r = self.config.appearance.border_radius
        painter.setPen(QPen(QColor(255, 255, 255, 25), 1))
        painter.setBrush(QBrush(bg))
        painter.drawRoundedRect(panel_rect, r, r)
        # Top highlight
        painter.setPen(QPen(QColor(255, 255, 255, 45), 1))
        painter.drawLine(pl + r, py + 1, pl + panel_w - r, py + 1)

        # ---- Icons ----
        icon_baseline = py + pad + base  # bottom of icon slot

        # Build inverse map: slots index → centers index (excludes dragged icon).
        slots_to_centers: dict[int, int] = {}
        for j, orig_i in enumerate(real_slot_map):
            if orig_i != -1:
                slots_to_centers[orig_i] = j

        for i, icon in enumerate(slots):
            if i not in slots_to_centers:
                continue  # dragged icon: slot excluded from layout, don't paint

            ci = slots_to_centers[i]
            scale = self._scales[i]
            scaled = int(base * scale)
            cx = pl + centers[ci]  # centre x in widget coords

            bounce = 0
            if hasattr(icon, "bounceOffset"):
                bounce = int(icon.bounceOffset)

            draw_x = cx - scaled // 2
            draw_y = icon_baseline - scaled - bounce  # bottom-anchored → grows upward

            if isinstance(icon, SeparatorIcon):
                # Thin vertical separator line
                painter.setPen(QPen(QColor(255, 255, 255, 30), 1))
                painter.drawLine(cx, py + 10, cx, py + self.panel_h - 10)
                continue

            painter.drawPixmap(QRect(draw_x, draw_y, scaled, scaled), icon._pixmap)

            # Label
            if self.config.show_labels and hasattr(icon, "app_entry"):
                painter.setPen(QColor(255, 255, 255, 220))
                f = painter.font()
                f.setPixelSize(self.config.label_font_size)
                painter.setFont(f)
                name = icon.app_entry.name
                if len(name) > 12:
                    name = name[:11] + "…"
                painter.drawText(
                    QRect(
                        cx - base,
                        draw_y - self.config.label_font_size - 4,
                        base * 2,
                        self.config.label_font_size + 4,
                    ),
                    Qt.AlignmentFlag.AlignCenter,
                    name,
                )

            # Running dot
            if hasattr(icon, "app_entry") and icon.app_entry.is_running:
                dot = 4
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(QColor(255, 255, 255, 220)))
                painter.drawEllipse(cx - dot // 2, icon_baseline - dot - 1, dot, dot)

            # Progress bar (under the icon, above the running dot)
            progress = getattr(icon, "progress", -1.0)
            if 0.0 <= progress <= 1.0:
                bar_w = int(base * 0.7)
                bar_h = 3
                bx = cx - bar_w // 2
                by = icon_baseline - 2
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(QColor(255, 255, 255, 60)))
                painter.drawRoundedRect(bx, by, bar_w, bar_h, bar_h // 2, bar_h // 2)
                if progress > 0:
                    painter.setBrush(QBrush(QColor(137, 220, 235, 230)))
                    painter.drawRoundedRect(
                        bx,
                        by,
                        max(bar_h, int(bar_w * progress)),
                        bar_h,
                        bar_h // 2,
                        bar_h // 2,
                    )

            # Badge
            if hasattr(icon, "badge_count") and icon.badge_count > 0:
                bx, by = draw_x + scaled - 9, draw_y + 9
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(QColor(255, 59, 48)))
                painter.drawEllipse(bx - 9, by - 9, 18, 18)
                txt = str(icon.badge_count) if icon.badge_count < 100 else "99+"
                painter.setPen(QColor(255, 255, 255))
                f = painter.font()
                f.setPixelSize(9)
                f.setBold(True)
                painter.setFont(f)
                painter.drawText(
                    bx - 9, by - 9, 18, 18, Qt.AlignmentFlag.AlignCenter, txt
                )

        # ---- Poof overlay (drag-to-unpin animation) ----
        # Drawn on top of the icon while poofProgress is active.
        for i, icon in enumerate(slots):
            poof = getattr(icon, "_poof_progress", 0.0)
            if poof <= 0.01:
                continue
            if i not in slots_to_centers:
                continue
            ci = slots_to_centers[i]
            scale = self._scales[i]
            cx = pl + centers[ci]
            # poof_scale: icon expands from 1× to ~1.6× as poof progresses
            poof_scale = 1.0 + poof * 0.6
            scaled = int(base * scale * poof_scale)
            # opacity fades from ~1.0 to 0.0 as poof progresses
            opacity = max(0.0, 1.0 - poof)
            draw_x = cx - scaled // 2
            draw_y = icon_baseline - scaled
            painter.save()
            painter.setOpacity(opacity)
            painter.drawPixmap(QRect(draw_x, draw_y, scaled, scaled), icon._pixmap)
            painter.restore()

        # ---- Trash ----
        if self.trash_icon:
            trash_x = pl + panel_w - pad - base
            # Separator line between unpinned apps (or pinned if no unpinned) and trash
            if slots:  # only draw if there are any icons to the left
                trash_gap = self._spacing * 3
                sep_x = trash_x - trash_gap // 2
                painter.setPen(QPen(QColor(255, 255, 255, 30), 1))
                painter.drawLine(sep_x, py + 10, sep_x, py + self.panel_h - 10)
            painter.drawPixmap(
                QRect(trash_x, icon_baseline - base, base, base),
                self.trash_icon._pixmap,
            )

        # ---- Folder-icon drag-hover ring ----
        # Drawn after main icons so the ring appears on top.
        for i, icon in enumerate(slots):
            if not getattr(icon, "drag_hover", False):
                continue
            if i not in slots_to_centers:
                continue
            ci = slots_to_centers[i]
            cx = pl + centers[ci]
            cy = icon_baseline - base // 2
            r = base // 2 + 4
            painter.save()
            painter.setPen(QPen(QColor(140, 200, 255, 200), 3))
            painter.setBrush(QColor(140, 200, 255, 40))
            painter.drawEllipse(cx - r, cy - r, r * 2, r * 2)
            painter.restore()

        # ---- Ghost drag placeholder ----
        # The ghost slot is already baked into centers[] by _compute_layout.
        # We just draw the ghost icon (semi-transparent) at that slot's position.
        if (
            self._ghost_pixmap is not None
            and self._ghost_alpha > 0.01
            and ghost_slot_pos >= 0
        ):
            ghost_slot_w = int(self._ghost_slot_width)
            ghost_draw_size = min(
                ghost_slot_w, base
            )  # scales up from 0 as the slot opens
            if ghost_draw_size > 4:
                gcx = pl + centers[ghost_slot_pos]
                gx = gcx - ghost_draw_size // 2
                gy = icon_baseline - ghost_draw_size

                painter.save()

                # Soft rounded background tile (grey-blue, like macOS placeholder)
                painter.setOpacity(self._ghost_alpha * 0.45)
                bubble_col = QColor(190, 190, 210, 230)
                br = ghost_draw_size // 5
                painter.setPen(QPen(QColor(255, 255, 255, 50), 1))
                painter.setBrush(QBrush(bubble_col))
                painter.drawRoundedRect(
                    gx, gy, ghost_draw_size, ghost_draw_size, br, br
                )

                # Ghost icon on top — full icon faded to ~55% opacity
                painter.setOpacity(self._ghost_alpha * 0.55)
                painter.drawPixmap(
                    QRect(gx, gy, ghost_draw_size, ghost_draw_size), self._ghost_pixmap
                )

                painter.restore()

        # ---- Hover name label (drawn on the DockBar surface above each icon) ----
        # Drawn last so it appears on top of everything else.
        for i, icon in enumerate(slots):
            if not hasattr(icon, "_preview_visible") or not icon._preview_visible:
                continue
            if not hasattr(icon, "app_entry"):
                continue
            if i not in slots_to_centers:
                continue  # dragged icon excluded

            ci = slots_to_centers[i]
            cx = pl + centers[ci]

            name = icon.app_entry.name
            f = painter.font()
            f.setPixelSize(12)
            f.setBold(False)
            painter.setFont(f)
            fm = painter.fontMetrics()
            text_w = fm.horizontalAdvance(name)
            text_h = fm.height()

            pad_x, pad_y = 10, 6
            lbl_w = text_w + pad_x * 2
            lbl_h = text_h + pad_y * 2

            lbl_x = cx - lbl_w // 2
            lbl_y = py - lbl_h - 8  # 8px gap above the panel background

            # Clamp horizontally inside widget
            lbl_x = max(4, min(lbl_x, self.width() - lbl_w - 4))

            # Background
            lbl_rect = QRect(lbl_x, lbl_y, lbl_w, lbl_h)
            painter.setPen(QPen(QColor(255, 255, 255, 50), 1))
            painter.setBrush(QBrush(QColor(30, 30, 46, 230)))
            painter.drawRoundedRect(lbl_rect, 6, 6)

            # Text
            painter.setPen(QColor(255, 255, 255, 230))
            painter.drawText(lbl_rect, Qt.AlignmentFlag.AlignCenter, name)

    # ------------------------------------------------------------------ #
    #  sizeHint
    # ------------------------------------------------------------------ #

    def sizeHint(self):
        if self.is_vertical:
            panel_h, _, _gsp, _pgsp, _rsm = self._compute_layout_vertical(
                [1.0] * len(self._icon_slots())
            )
            return QSize(self.panel_h + self.zoom_overflow, panel_h)
        else:
            panel_w, _, _gsp, _pgsp, _rsm = self._compute_layout(
                [1.0] * len(self._icon_slots())
            )
            return QSize(panel_w, self.panel_h + self.zoom_overflow)

    # ------------------------------------------------------------------ #
    #  Running apps
    # ------------------------------------------------------------------ #

    def update_running_apps(self, apps: dict[str, list[int]]):
        self._last_running = apps.copy()

        for icon in self.pinned_icons:
            if not hasattr(icon, "app_entry"):
                continue
            dp = icon.app_entry.desktop_path
            was_running = icon.app_entry.is_running
            icon.app_entry.is_running = dp in apps

            # Extract window IDs and titles from the new format
            window_info = apps.get(dp, [])
            if window_info:
                icon.app_entry.window_ids = [wid for wid, _ in window_info]
                icon.app_entry.window_titles = {
                    str(wid): title for wid, title in window_info
                }
            else:
                icon.app_entry.window_ids = []
                icon.app_entry.window_titles = {}

            # Bounce newly-launched apps that were already displayed
            if (
                not was_running
                and icon.app_entry.is_running
                and self.config.bounce_on_launch
                and not getattr(self, "_suppress_bounce", False)
            ):
                icon.start_bounce()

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
                if self.config.bounce_on_launch and not getattr(
                    self, "_suppress_bounce", False
                ):
                    icon.start_bounce()
                self.running_icons.append(icon)

        self._reset_scales()
        self._place_hit_widgets()
        self.update()
        # Apps that were already running when the dock started don't bounce;
        # subsequent updates reflect real launches.
        self._suppress_bounce = False

    # ------------------------------------------------------------------ #
    #  Pin / unpin / reorder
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
        app_entry = parse_desktop_file(desktop_path)
        if not app_entry:
            return

        # If pinning a currently running unpinned app (index is None),
        # add it to the end of pinned apps area
        if index is None:
            # Find the last non-separator position
            self.config.pinned_apps.append(desktop_path)
        else:
            self.config.pinned_apps.insert(index, desktop_path)

        self._save_config()
        self._rebuild()

    def unpin_app(self, desktop_path: str):
        if desktop_path not in self.config.pinned_apps:
            return
        self.config.pinned_apps.remove(desktop_path)
        self._save_config()
        self._rebuild()

    def add_separator(self, index: int | None = None):
        """Insert a visual separator into the pinned list."""
        if index is None:
            self.config.pinned_apps.append(SEPARATOR_TOKEN)
        else:
            self.config.pinned_apps.insert(index, SEPARATOR_TOKEN)
        self._save_config()
        self._rebuild()

    def add_folder(self, name: str, children: list[str] | None = None):
        """Create a new folder and optionally populate it."""
        children = children or []
        if name in self.config.pinned_folders:
            n = 2
            while f"{name} {n}" in self.config.pinned_folders:
                n += 1
            name = f"{name} {n}"
        self.config.pinned_folders[name] = children
        self._save_config()
        self._rebuild()

    def remove_folder(self, name: str):
        """Remove a folder from the config and dock."""
        if name not in self.config.pinned_folders:
            return
        del self.config.pinned_folders[name]
        self._save_config()
        self._rebuild()

    def add_home_folder(self, folder_path: str):
        """Add a filesystem directory folder to the dock."""
        if folder_path in self.config.pinned_home_folders:
            return
        self.config.pinned_home_folders.append(folder_path)
        self._save_config()
        self._rebuild()

    def remove_home_folder(self, folder_path: str):
        """Remove a filesystem directory folder from the dock."""
        if folder_path not in self.config.pinned_home_folders:
            return
        self.config.pinned_home_folders.remove(folder_path)
        self.config.home_folder_views.pop(folder_path, None)
        self._save_config()
        self._rebuild()

    def add_app_to_folder(self, folder_name: str, desktop_path: str):
        """Append a .desktop path to an existing folder."""
        if folder_name not in self.config.pinned_folders:
            return
        if desktop_path in self.config.pinned_folders[folder_name]:
            return
        self.config.pinned_folders[folder_name].append(desktop_path)
        self._save_config()
        self._rebuild()

    def reorder_pinned_app(self, desktop_path: str, new_index: int):
        """new_index counts pinned *app* slots (separators/folders excluded)."""
        try:
            old = self.config.pinned_apps.index(desktop_path)
        except ValueError:
            return
        # Convert app-slot index into an index within pinned_apps
        # (which also contains SEPARATOR_TOKEN entries)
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
        self._save_config()

        # Animate the reorder instead of instant rebuild
        self._animate_reorder()

    def _animate_reorder(self):
        """Smoothly animate icon positions after reordering."""
        from PyQt6.QtCore import QParallelAnimationGroup, QPropertyAnimation

        # Store current positions
        old_positions = {}
        for icon in self.pinned_icons:
            if hasattr(icon, "app_entry"):
                old_positions[icon] = icon.pos()

        # Rebuild to get new order
        self._rebuild()

        # Animate from old to new positions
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

    def _rebuild(self):
        for icon in self.pinned_icons:
            icon.deleteLater()
        self.pinned_icons.clear()
        for icon in self.running_icons:
            icon.deleteLater()
        self.running_icons.clear()
        for icon in self.home_folder_icons:
            icon.deleteLater()
        self.home_folder_icons.clear()
        if self.trash_icon:
            self.trash_icon.deleteLater()
            self.trash_icon = None
        # Reset cached auto-separators so they're recreated with the right parent
        if self._sep_pinned_running is not None:
            self._sep_pinned_running.deleteLater()
            self._sep_pinned_running = None
        if self._sep_apps_home is not None:
            self._sep_apps_home.deleteLater()
            self._sep_apps_home = None
        self.load_icons()
        # Re-apply running-app state so indicators survive the rebuild.
        # Suppress the bounce (these apps didn't just launch).
        if getattr(self, "_last_running", None):
            self._suppress_bounce = True
            try:
                self.update_running_apps(self._last_running)
            finally:
                self._suppress_bounce = False
        # Panel width changed — refresh input region so clicks land correctly.
        dock_window = self.window()
        if hasattr(dock_window, "update_input_region"):
            dock_window.update_input_region()

    def apply_config(self, config: "DockConfig"):
        """Apply a new configuration (e.g. from Preferences) and rebuild the dock."""
        self.config = config
        self._rebuild()
        self.update()
        dock_window = self.window()
        if hasattr(dock_window, "position_dock"):
            dock_window.position_dock()

    # ------------------------------------------------------------------ #
    #  Drag & drop
    # ------------------------------------------------------------------ #

    def dragEnterEvent(self, event):
        mime = event.mimeData()
        if (
            mime.hasFormat("application/x-linxdock-reorder")
            or mime.hasFormat("application/x-linxdock-pin")
            or mime.hasFormat("application/x-linxpad-desktop-path")
        ):
            event.acceptProposedAction()
            # Find the pixmap of the icon being dragged so we can render a ghost
            ghost_pixmap = None
            if mime.hasFormat("application/x-linxdock-reorder"):
                dp = bytes(mime.data("application/x-linxdock-reorder")).decode("utf-8")
                # Track which pinned icon is currently being dragged so
                # dragLeaveEvent (which has no mimeData) can read it.
                self._active_reorder_path = dp
                for icon in self.pinned_icons:
                    if hasattr(icon, "app_entry") and icon.app_entry.desktop_path == dp:
                        ghost_pixmap = icon._pixmap
                        break
            elif mime.hasFormat("application/x-linxdock-pin"):
                # Unpinned running app being dragged into the pinned area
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
                    # Try to load the icon from the desktop file directly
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
            # Allow file drags to pass through to child folder-icon widgets.
            # Also light up the trash icon if the cursor is over it.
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
                # Update trash hover highlight as cursor moves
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
        # QDragLeaveEvent has no mimeData — use _active_reorder_path which was
        # captured in dragEnterEvent when the drag first entered the dock.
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
        # A drop landed inside the dock — cancel any pending drag-to-unpin.
        self._drag_left_dock_path = None
        self._active_reorder_path = None
        mime = event.mimeData()
        if mime.hasFormat("application/x-linxdock-reorder"):
            dp = bytes(mime.data("application/x-linxdock-reorder")).decode("utf-8")
            self.reorder_pinned_app(dp, self.insertion_index)
            event.acceptProposedAction()
        elif mime.hasFormat("application/x-linxdock-pin"):
            # Unpinned running app dragged into the pinned area — pin it at the
            # drop position so it stays in the dock permanently.
            dp = bytes(mime.data("application/x-linxdock-pin")).decode("utf-8")
            self.pin_app(dp, self.insertion_index)
            event.acceptProposedAction()
        elif mime.hasFormat("application/x-linxpad-desktop-path"):
            dp = bytes(mime.data("application/x-linxpad-desktop-path")).decode("utf-8")
            self.pin_app(dp, self.insertion_index)
            event.acceptProposedAction()
        elif mime.hasUrls():
            # File drag from an external source (e.g. file manager).
            # Delegate to whichever child widget the cursor is over.
            pos = event.position().toPoint()
            target = self._icon_at(pos.x(), pos.y())
            if target is self.trash_icon and self.trash_icon is not None:
                paths = [url.toLocalFile() for url in mime.urls() if url.isLocalFile()]
                if paths:
                    self.trash_icon.move_files_to_trash(paths)
                event.acceptProposedAction()
            else:
                # May be a folder icon — let the child handle it.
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

    def _get_drop_index(self, widget_x: int) -> int:
        """Pinned-app insertion index for a drop at widget_x.

        Always computed against the base layout (no ghost slots injected) so the
        hit-test zones stay stable regardless of the animated slot widths.
        The dragged icon is included in this calculation so its original slot
        contributes to the drop zone boundaries.
        """
        saved_w = self._ghost_slot_width
        saved_prev_w = self._ghost_prev_slot_width
        saved_path = self._dragged_desktop_path
        # Temporarily suppress ghosts and dragged-exclusion for a clean base layout.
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
        self._ghost_slot_width = 0.0  # slot starts closed
        self._ghost_target_slot_width = float(
            self._base
        )  # animate open to full icon size
        self._ghost_alpha = 0.0
        self._ghost_target_alpha = 1.0
        self._ghost_prev_index = -1
        self._ghost_prev_slot_width = 0.0
        self._dragged_desktop_path = dragged_path
        if not self._anim_timer.isActive():
            self._anim_timer.start()

    def _update_ghost(self, insertion_index: int):
        """Move the ghost slot to a new insertion index with an animated transition.

        The old slot starts closing while the new slot opens — producing a smooth
        slide effect (fix B).
        """
        if insertion_index == self._ghost_index:
            return
        # Hand the current slot width off to the previous-slot closing animation.
        self._ghost_prev_index = self._ghost_index
        self._ghost_prev_slot_width = self._ghost_slot_width
        # Open a fresh slot at the new index.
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

    # ------------------------------------------------------------------ #
    #  D-Bus handlers
    # ------------------------------------------------------------------ #

    def handle_set_badge(self, desktop_path: str, count: int):
        for icon in self.pinned_icons + self.running_icons:
            if (
                hasattr(icon, "app_entry")
                and icon.app_entry.desktop_path == desktop_path
            ):
                icon.badge_count = count
                icon.app_entry.badge_count = count
                self.update()
                break

    def handle_set_progress(self, desktop_path: str, progress: float):
        for icon in self.pinned_icons + self.running_icons:
            if (
                hasattr(icon, "app_entry")
                and icon.app_entry.desktop_path == desktop_path
            ):
                icon.progress = progress
                icon.app_entry.progress = progress
                self.update()
                break

    def handle_bounce_app(self, desktop_path: str):
        if not self.config.bounce_on_notify:
            return
        for icon in self.pinned_icons + self.running_icons:
            if (
                hasattr(icon, "app_entry")
                and icon.app_entry.desktop_path == desktop_path
            ):
                icon.start_bounce()
                break
