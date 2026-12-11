"""Dock bar widget — full-width transparent canvas, panel drawn centred."""

import logging

from PyQt6.QtCore import QSize, QTimer
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QWidget

from .app_icon import AppIcon
from .config import DockConfig
from .desktop_entry import parse_desktop_file
from .dock_bar_drag_drop import DockBarDragDrop
from .dock_bar_layout import (
    SeparatorIcon,
    compute_layout,
    compute_layout_vertical,
    panel_left,
    slot_width,
)
from .dock_bar_mouse import DockBarMouseEvents
from .dock_bar_paint import paint_dock_bar
from .dock_bar_pinning import SEPARATOR_TOKEN, DockBarPinning
from .dock_bar_state import RunningAppsState
from .dock_bar_zoom import DockBarZoom
from .folder_icon import HomeDirFolderIcon
from .trash_icon import TrashIcon

logger = logging.getLogger(__name__)


class DockBar(
    DockBarMouseEvents,
    DockBarZoom,
    DockBarDragDrop,
    RunningAppsState,
    DockBarPinning,
    QWidget,
):
    """Full-width transparent widget. Panel + icons drawn manually."""

    def __init__(self, parent, config: DockConfig):
        super().__init__(parent)
        self.config = config
        self.setObjectName("DockBar")
        self.pinned_icons: list = []
        self.trash_icon: TrashIcon | None = None
        self.home_folder_icons: list = []

        # Initialise running-apps state (running_icons, _last_running, _suppress_bounce)
        self._init_running_apps_state()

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
        self._last_target = None
        self._drag_ghost_pixmap = None
        self._drag_ghost_path: str | None = None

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

        # Current and target scales per icon slot (index matches _icon_slots())
        self._scales: list[float] = []
        self._target_scales: list[float] = []

        # Last known global cursor x, used by _refresh_zoom() to recompute
        # zoom without resetting to 1.0 when running-app layout changes.
        self._last_cursor_x: int | None = None

        # 60fps animation timer
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(1000 // 60)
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

    def _persist(self) -> bool:
        """Persist the current config to disk.

        Uniform alias for ``_save_config()`` so that task 3.3.9 can replace
        all call sites with a single consistent name.  Routes through
        ``DockWindow._persist()`` (which sets ``_saving_config``) when a
        DockWindow parent is available; falls back to a direct
        ``save_config()`` otherwise (e.g. unit tests).
        """
        return self._save_config()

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
        from .inline_tooltip import TOOLTIP_HEADROOM

        return (
            int(self.config.icon_size * (self.config.zoom_factor - 1.0))
            + 8
            + TOOLTIP_HEADROOM
        )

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
        return slot_width(icon, self._base)

    def _compute_layout(self, scales: list[float]) -> tuple:
        """
        Returns (panel_w, centers, ghost_slot_pos, ghost_prev_slot_pos, real_slot_map).
        Delegates to the standalone compute_layout function.
        """
        return compute_layout(
            slots=self._icon_slots(),
            scales=scales,
            base=self._base,
            spacing=self._spacing,
            pad=self._pad,
            ghost_index=self._ghost_index,
            ghost_slot_width=self._ghost_slot_width,
            ghost_target_slot_width=self._ghost_target_slot_width,
            ghost_prev_index=self._ghost_prev_index,
            ghost_prev_slot_width=self._ghost_prev_slot_width,
            dragged_desktop_path=self._dragged_desktop_path,
            pinned_icons=self.pinned_icons,
        )

    def _compute_layout_vertical(self, scales: list[float]) -> tuple:
        """
        Returns (panel_h, centers, ghost_slot_pos, ghost_prev_slot_pos, real_slot_map).
        Delegates to the standalone compute_layout_vertical function.
        """
        return compute_layout_vertical(
            slots=self._icon_slots(),
            scales=scales,
            base=self._base,
            spacing=self._spacing,
            pad=self._pad,
            ghost_index=self._ghost_index,
            ghost_slot_width=self._ghost_slot_width,
            ghost_prev_index=self._ghost_prev_index,
            ghost_prev_slot_width=self._ghost_prev_slot_width,
            dragged_desktop_path=self._dragged_desktop_path,
            pinned_icons=self.pinned_icons,
        )

    def _panel_left(self, panel_w: int) -> int:
        """X position of panel left edge within the full-width widget."""
        return panel_left(panel_w, self.width())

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

        for folder_path in self.config.pinned_home_folders:
            vtype = self.config.home_folder_views.get(folder_path, "fan_stack")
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
        self._refresh_zoom()
        self._place_hit_widgets()
        self.update()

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
        paint_dock_bar(
            painter,
            slots=slots,
            scales=self._scales,
            centers=centers,
            ghost_slot_pos=ghost_slot_pos,
            real_slot_map=real_slot_map,
            panel_w=panel_w,
            panel_l=self._panel_left(panel_w),
            panel_y=self.panel_y_offset,
            panel_h=self.panel_h,
            base=self._base,
            pad=self._pad,
            spacing=self._spacing,
            config=self.config,
            trash_icon=self.trash_icon,
            ghost_pixmap=self._ghost_pixmap,
            ghost_alpha=self._ghost_alpha,
            ghost_slot_width=self._ghost_slot_width,
            widget_width=self.width(),
        )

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
    #  Pin / unpin / reorder  (implemented in DockBarPinning mixin)
    # ------------------------------------------------------------------ #

    def closeEvent(self, event):
        """Stop the trash scanner thread; child widgets get no closeEvent."""
        if self.trash_icon:
            self.trash_icon.stop_scanner()
        super().closeEvent(event)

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
            self.trash_icon.stop_scanner()  # join the thread before deferred deletion
            self.trash_icon.close()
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
