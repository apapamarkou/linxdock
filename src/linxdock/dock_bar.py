"""Dock bar widget — full-width transparent canvas, panel drawn centred."""

import logging
import math

from PyQt6.QtCore import QRect, QSize, Qt, QTimer
from PyQt6.QtGui import QBrush, QColor, QCursor, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from .animations import compute_zoom_scale
from .app_icon import AppIcon
from .config import DockConfig
from .context_menu import create_dock_context_menu
from .desktop_entry import parse_desktop_file
from .folder_icon import FolderIcon
from .trash_icon import TrashIcon

logger = logging.getLogger(__name__)

# Zoom animation: interpolate toward target at this rate per frame (0-1)
_ZOOM_LERP = 0.25
_FPS = 60


class DockBar(QWidget):
    """Full-width transparent widget. Panel + icons drawn manually."""

    def __init__(self, parent, config: DockConfig):
        super().__init__(parent)
        self.config = config
        self.setObjectName("DockBar")
        self.pinned_icons: list = []
        self.running_icons: list = []
        self.trash_icon: TrashIcon | None = None

        # panel_y_offset: set by DockWindow.position_dock — y where panel top sits
        self.panel_y_offset: int = 0

        self.insertion_index = None
        self.setAcceptDrops(True)
        self.setMouseTracking(True)

        # Current and target scales per icon slot (index matches _icon_slots())
        self._scales: list[float] = []
        self._target_scales: list[float] = []

        # 60fps animation timer
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(1000 // _FPS)
        self._anim_timer.timeout.connect(self._tick)

        self.load_icons()

    # ------------------------------------------------------------------ #
    #  Geometry helpers
    # ------------------------------------------------------------------ #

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
        return list(self.pinned_icons) + list(self.running_icons)

    def _all_icons(self) -> list:
        return self._icon_slots() + ([self.trash_icon] if self.trash_icon else [])

    # ------------------------------------------------------------------ #
    #  Panel width & icon positions (given scales)
    # ------------------------------------------------------------------ #

    def _compute_layout(self, scales: list[float]) -> tuple[int, list[int]]:
        """
        Returns (panel_width, list_of_icon_center_x_in_panel_coords).
        panel_coords: x=0 is left edge of panel.
        """
        slots = self._icon_slots()
        n = len(slots)
        base = self._base
        sp = self._spacing
        pad = self._pad

        # Each slot width = base * scale (scaled icon + neighbours push apart)
        slot_widths = [int(base * s) for s in scales]
        icons_w = sum(slot_widths) + sp * max(n - 1, 0)

        # Trash always base size, separated by a larger gap
        trash_gap = sp * 3
        trash_w = base

        panel_w = pad + icons_w + trash_gap + trash_w + pad

        # Centre x of each icon slot (in panel coords)
        centers = []
        x = pad
        for w in slot_widths:
            centers.append(x + w // 2)
            x += w + sp

        return panel_w, centers

    def _panel_left(self, panel_w: int) -> int:
        """X position of panel left edge within the full-width widget."""
        return (self.width() - panel_w) // 2

    # ------------------------------------------------------------------ #
    #  Icon loading
    # ------------------------------------------------------------------ #

    def load_icons(self):
        for desktop_path in self.config.pinned_apps:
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
        panel_w, centers = self._compute_layout(self._scales)
        pl = self._panel_left(panel_w)
        py = self.panel_y_offset
        base = self._base
        pad = self._pad

        for i, icon in enumerate(slots):
            cx = pl + centers[i]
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
        """Interpolate current scales toward targets, repaint."""
        done = True
        for i in range(len(self._scales)):
            diff = self._target_scales[i] - self._scales[i]
            if abs(diff) > 0.005:
                self._scales[i] += diff * _ZOOM_LERP
                done = False
            else:
                self._scales[i] = self._target_scales[i]

        self._place_hit_widgets()
        self.update()

        if done:
            self._anim_timer.stop()

    def _apply_zoom(self, cursor_x_global: int):
        """Compute target scales from global cursor x."""
        if not self.config.zoom_enabled:
            return
        slots = self._icon_slots()
        panel_w, centers = self._compute_layout(self._scales)
        pl = self._panel_left(panel_w)

        # cursor in panel coords
        cursor_panel_x = cursor_x_global - self.mapToGlobal(self.rect().topLeft()).x() - pl

        targets = []
        for i, icon in enumerate(slots):
            cx = centers[i]
            s = compute_zoom_scale(
                cursor_panel_x, cx,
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

    def mouseMoveEvent(self, event):
        gx = self.mapToGlobal(event.pos()).x()
        self._apply_zoom(gx)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        # Only reset zoom if cursor truly left the panel area (not just moved to a child widget)
        from PyQt6.QtGui import QCursor
        gp = QCursor.pos()
        lp = self.mapFromGlobal(gp)
        panel_w, _ = self._compute_layout(self._scales)
        pl = self._panel_left(panel_w)
        py = self.panel_y_offset
        in_panel = (pl <= lp.x() <= pl + panel_w and py <= lp.y() <= py + self.panel_h)
        if not in_panel:
            self._reset_zoom()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            menu = create_dock_context_menu(self, self)
            menu.exec(event.globalPosition().toPoint())
        else:
            super().mouseReleaseEvent(event)

    # ------------------------------------------------------------------ #
    #  Paint
    # ------------------------------------------------------------------ #

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        slots = self._icon_slots()
        panel_w, centers = self._compute_layout(self._scales)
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

        for i, icon in enumerate(slots):
            scale = self._scales[i]
            scaled = int(base * scale)
            cx = pl + centers[i]  # centre x in widget coords

            draw_x = cx - scaled // 2
            draw_y = icon_baseline - scaled  # bottom-anchored → grows upward

            painter.drawPixmap(QRect(draw_x, draw_y, scaled, scaled), icon._pixmap)

            # Running dot
            if hasattr(icon, "app_entry") and icon.app_entry.is_running:
                dot = 4
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(QColor(255, 255, 255, 220)))
                painter.drawEllipse(cx - dot // 2, icon_baseline - dot - 1, dot, dot)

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
                painter.drawText(bx - 9, by - 9, 18, 18, Qt.AlignmentFlag.AlignCenter, txt)

        # ---- Trash ----
        if self.trash_icon:
            trash_x = pl + panel_w - pad - base
            painter.drawPixmap(QRect(trash_x, icon_baseline - base, base, base),
                               self.trash_icon._pixmap)

        # ---- Insertion indicator ----
        if self.insertion_index is not None and slots:
            painter.setPen(QPen(QColor(255, 255, 255, 180), 2))
            if self.insertion_index == 0:
                ix = pl + centers[0] - base // 2 - 3
            elif self.insertion_index >= len(slots):
                ix = pl + centers[-1] + base // 2 + 3
            else:
                ix = (pl + centers[self.insertion_index - 1] + base // 2 +
                      pl + centers[self.insertion_index] - base // 2) // 2
            painter.drawLine(ix, py + 4, ix, py + self.panel_h - 4)

    # ------------------------------------------------------------------ #
    #  sizeHint
    # ------------------------------------------------------------------ #

    def sizeHint(self):
        panel_w, _ = self._compute_layout([1.0] * len(self._icon_slots()))
        return QSize(panel_w, self.panel_h + self.zoom_overflow)

    # ------------------------------------------------------------------ #
    #  Running apps
    # ------------------------------------------------------------------ #

    def update_running_apps(self, apps: dict[str, list[int]]):
        for icon in self.pinned_icons:
            if not hasattr(icon, "app_entry"):
                continue
            dp = icon.app_entry.desktop_path
            icon.app_entry.is_running = dp in apps
            icon.app_entry.window_ids = apps.get(dp, [])

        pinned_paths = {i.app_entry.desktop_path for i in self.pinned_icons if hasattr(i, "app_entry")}
        unpinned = {p: w for p, w in apps.items() if p not in pinned_paths}

        for icon in list(self.running_icons):
            if icon.app_entry.desktop_path not in unpinned:
                icon.deleteLater()
                self.running_icons.remove(icon)

        for path, wids in unpinned.items():
            if any(i.app_entry.desktop_path == path for i in self.running_icons):
                continue
            app_entry = parse_desktop_file(path)
            if app_entry:
                app_entry.is_running = True
                app_entry.window_ids = wids
                icon = AppIcon(app_entry, self.config)
                icon.setParent(self)
                icon.hide()
                self.running_icons.append(icon)

        self._reset_scales()
        self._place_hit_widgets()
        self.update()

    # ------------------------------------------------------------------ #
    #  Pin / unpin / reorder
    # ------------------------------------------------------------------ #

    def pin_app(self, desktop_path: str, index: int | None = None):
        if desktop_path in self.config.pinned_apps:
            return
        app_entry = parse_desktop_file(desktop_path)
        if not app_entry:
            return
        if index is None:
            self.config.pinned_apps.append(desktop_path)
        else:
            self.config.pinned_apps.insert(index, desktop_path)
        from .config import save_config
        save_config(self.config)
        self._rebuild()

    def unpin_app(self, desktop_path: str):
        if desktop_path not in self.config.pinned_apps:
            return
        self.config.pinned_apps.remove(desktop_path)
        from .config import save_config
        save_config(self.config)
        self._rebuild()

    def reorder_pinned_app(self, desktop_path: str, new_index: int):
        try:
            old = self.config.pinned_apps.index(desktop_path)
        except ValueError:
            return
        if new_index is None:
            new_index = len(self.config.pinned_apps)
        new_index = max(0, min(new_index, len(self.config.pinned_apps)))
        self.config.pinned_apps.insert(new_index, self.config.pinned_apps.pop(old))
        from .config import save_config
        save_config(self.config)
        self._rebuild()

    def _rebuild(self):
        for icon in self.pinned_icons:
            icon.deleteLater()
        self.pinned_icons.clear()
        if self.trash_icon:
            self.trash_icon.deleteLater()
            self.trash_icon = None
        self.load_icons()

    # ------------------------------------------------------------------ #
    #  Drag & drop
    # ------------------------------------------------------------------ #

    def dragEnterEvent(self, event):
        mime = event.mimeData()
        if mime.hasFormat("application/x-linxdock-reorder") or \
                mime.hasFormat("application/x-linxpad-desktop-path"):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if not (event.mimeData().hasFormat("application/x-linxdock-reorder") or
                event.mimeData().hasFormat("application/x-linxpad-desktop-path")):
            event.ignore()
            return
        self.insertion_index = self._get_drop_index(event.position().toPoint().x())
        self.update()
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self.insertion_index = None
        self.update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        mime = event.mimeData()
        if mime.hasFormat("application/x-linxdock-reorder"):
            dp = bytes(mime.data("application/x-linxdock-reorder")).decode("utf-8")
            self.reorder_pinned_app(dp, self.insertion_index)
            event.acceptProposedAction()
        elif mime.hasFormat("application/x-linxpad-desktop-path"):
            dp = bytes(mime.data("application/x-linxpad-desktop-path")).decode("utf-8")
            self.pin_app(dp, self.insertion_index)
            event.acceptProposedAction()
        else:
            event.ignore()
        self.insertion_index = None
        self.update()

    def _get_drop_index(self, widget_x: int) -> int:
        panel_w, centers = self._compute_layout(self._scales)
        pl = self._panel_left(panel_w)
        slots = self._icon_slots()
        for i, cx in enumerate(centers):
            if widget_x < pl + cx:
                return i
        return len(slots)

    # ------------------------------------------------------------------ #
    #  D-Bus handlers
    # ------------------------------------------------------------------ #

    def handle_set_badge(self, desktop_path: str, count: int):
        for icon in self.pinned_icons + self.running_icons:
            if hasattr(icon, "app_entry") and icon.app_entry.desktop_path == desktop_path:
                icon.badge_count = count
                icon.app_entry.badge_count = count
                self.update()
                break

    def handle_set_progress(self, desktop_path: str, progress: float):
        for icon in self.pinned_icons + self.running_icons:
            if hasattr(icon, "app_entry") and icon.app_entry.desktop_path == desktop_path:
                icon.progress = progress
                icon.app_entry.progress = progress
                self.update()
                break

    def handle_bounce_app(self, desktop_path: str):
        for icon in self.pinned_icons + self.running_icons:
            if hasattr(icon, "app_entry") and icon.app_entry.desktop_path == desktop_path:
                icon.start_bounce()
                break
