"""Main dock window."""

import logging
import os
import subprocess

from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPropertyAnimation,
    Qt,
    QTimer,
    QVariantAnimation,
)
from PyQt6.QtGui import QRegion
from PyQt6.QtWidgets import QApplication, QWidget

from .config import DockConfig
from .dbus_adapter import register_dbus_adapter
from .dock_bar import DockBar
from .dock_bar_state import RunningAppsMap
from .layer_shell import apply_layer_shell
from .task_manager import TaskManager

logger = logging.getLogger(__name__)


class DockWindow(QWidget):
    """Main dock window — full-width transparent, panel drawn centred."""

    def __init__(self, config: DockConfig):
        super().__init__()
        self.config = config
        self.layer_shell_active = False
        self.setup_window()

        self.dock_bar = DockBar(self, config)

        # Apply layer-shell before first show() — properties are read at surface creation
        if self.use_layer_shell:
            self.winId()  # force native QWindow creation so windowHandle() is not None
            panel_h, _zoom_overflow, win_h = self._dock_sizes()
            ok = apply_layer_shell(
                self.windowHandle(),
                self.config.position,
                exclusive_zone=0 if self.config.auto_hide else panel_h,
                size=(0, win_h),
            )
            self.layer_shell_active = ok

        self.auto_hide_state = "visible"
        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.start_hide)
        self.show_animation = None
        self.hide_animation = None

        if self.config.auto_hide:
            QTimer.singleShot(2000, self._init_auto_hide)

        self.task_manager = None
        self.kwin_backend = None

        is_kde = "kde" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
        if self.is_wayland and is_kde:
            self._start_kwin_backend()
            # Re-arm the monitor 500ms after the event loop starts so KWin's
            # initial callDBus() snapshot lands on an active message queue.
            if self.kwin_backend is not None:
                QTimer.singleShot(500, self.kwin_backend._load_monitor)
        else:
            self.task_manager = TaskManager(self)
            self.task_manager.running_apps_changed.connect(
                self._on_running_apps_changed
            )
            self.task_manager.start()

        self._dbus_host, self._dbus_adapter = register_dbus_adapter(self.dock_bar)
        if self._dbus_adapter:
            try:
                self._dbus_adapter.DockReady()
            except (AttributeError, RuntimeError):
                pass

        if self.screen():
            self.screen().geometryChanged.connect(lambda _: self.position_dock())

        # Watch the config file so Preferences (run as a child process on
        # Wayland+layer-shell) is applied live when it saves.
        from PyQt6.QtCore import QFileSystemWatcher

        from .config import get_config_path

        self._saving_config = False
        self._config_watcher = QFileSystemWatcher([str(get_config_path())], self)
        self._config_reload_timer = QTimer(self)
        self._config_reload_timer.setSingleShot(True)
        self._config_reload_timer.timeout.connect(self._reload_config_if_changed)
        self._config_watcher.fileChanged.connect(self._on_config_file_changed)

    def _on_config_file_changed(self, _path: str):
        if self._saving_config:
            logger.debug("Config file changed during save, skipping reload")
            return
        # Re-add (the file may have been replaced) and debounce
        from .config import get_config_path

        path = str(get_config_path())
        if path not in self._config_watcher.files():
            self._config_watcher.addPath(path)
        self._config_reload_timer.start(500)

    def _reload_config_if_changed(self):
        from dataclasses import asdict

        from .config import load_config

        try:
            new_config = load_config()
        except (OSError, ValueError, KeyError, TypeError) as e:
            logger.error(f"Config reload failed: {e}")
            return
        if asdict(new_config) == asdict(self.config):
            return  # our own save (pin/unpin), nothing to apply
        logger.info("Config changed on disk (Preferences); applying")
        self.config = new_config
        self.dock_bar.apply_config(new_config)
        self.position_dock()

    def _start_kwin_backend(self):
        """Start KWinBackend for KDE Plasma 6 Wayland."""
        try:
            from . import window_control
            from .desktop_entry import DesktopIndex
            from .kwin_backend import KWinBackend

            index = DesktopIndex()
            self.kwin_backend = KWinBackend(index, self)
            self.kwin_backend.windows_changed.connect(self._on_running_apps_changed)
            window_control.window_backend = self.kwin_backend
            self.kwin_backend.start()
            logger.info("KWinBackend started for KDE Wayland")
        except RuntimeError as e:
            logger.warning(
                f"KWinBackend failed to start: {e}; falling back to TaskManager"
            )
            self.kwin_backend = None
            self.task_manager = TaskManager(self)
            self.task_manager.running_apps_changed.connect(
                self._on_running_apps_changed
            )
            self.task_manager.start()

    def setup_window(self):
        from PyQt6.QtGui import QGuiApplication

        self.is_wayland = QGuiApplication.platformName() == "wayland"
        is_gnome = "gnome" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
        self.use_layer_shell = self.is_wayland and not is_gnome

        if not self.is_wayland:
            # X11: keep original flags exactly
            flags = (
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.Tool
                | Qt.WindowType.X11BypassWindowManagerHint
            )
        elif self.use_layer_shell:
            # Wayland + layer-shell: FramelessHint only; layer-shell controls stacking
            flags = Qt.WindowType.FramelessWindowHint
        else:
            # Wayland + GNOME fallback: best-effort normal window
            flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool

        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

    def _dock_sizes(self) -> tuple:
        """Return (panel_h, zoom_overflow, win_h)."""
        panel_h = self.config.icon_size + self.config.appearance.padding * 2
        from .inline_tooltip import TOOLTIP_HEADROOM

        zoom_overflow = (
            int(self.config.icon_size * (self.config.zoom_factor - 1.0))
            + 8
            + TOOLTIP_HEADROOM
        )
        return panel_h, zoom_overflow, panel_h + zoom_overflow

    def showEvent(self, event):
        super().showEvent(event)
        # position_dock needs winId to exist for strut; schedule after show
        QTimer.singleShot(50, self.position_dock)

    def position_dock(self):
        screen = self.screen() or QApplication.primaryScreen()
        if not screen:
            return

        geo = screen.geometry()
        panel_h, zoom_overflow, win_h = self._dock_sizes()

        if self.layer_shell_active:
            # Layer-shell: compositor handles x/y; we only set size.
            # Desired size and exclusive zone are fixed at init, so refresh
            # them when icon size / zoom change.
            if self.windowHandle() is not None:
                apply_layer_shell(
                    self.windowHandle(),
                    self.config.position,
                    exclusive_zone=0 if self.config.auto_hide else panel_h,
                    size=(0, win_h),
                )
            self.resize(geo.width(), win_h)
            self.dock_bar.setGeometry(0, 0, geo.width(), win_h)
            self.dock_bar.panel_y_offset = zoom_overflow
            self._ls_sync_auto_hide()
            self.dock_bar.refresh_layout()
            self.update_input_region()
            logger.info("layer-shell active")
        else:
            # X11 or GNOME fallback: full positioning
            win_w = geo.width()
            win_x = geo.x()
            win_y = geo.y() + geo.height() - win_h
            self.setGeometry(win_x, win_y, win_w, win_h)
            self.dock_bar.setGeometry(0, 0, win_w, win_h)
            self.dock_bar.panel_y_offset = zoom_overflow
            self.dock_bar.refresh_layout()
            if self.is_wayland:
                # Reached for GNOME/Mutter by design, and for any Wayland
                # session where layer-shell init failed (missing/incompatible
                # libLayerShellQt, unresolved symbols, or compositor lacks the
                # layer-shell protocol). This branch is live fallback code.
                logger.info(
                    "Wayland without layer-shell: normal window mode, "
                    "no reserved area"
                )
            else:
                self._set_strut(panel_h, geo)
                logger.info("X11 strut")
            logger.info(
                f"position_dock: win=({win_x},{win_y},{win_w},{win_h}) panel_y={zoom_overflow}"
            )

    def update_input_region(self):
        """Restrict input to the visible dock area.

        On Wayland, setMask translates to wl_surface.set_input_region so the
        transparent areas outside the panel pass clicks through to windows below.
        """
        screen = self.screen() or QApplication.primaryScreen()
        if not screen:
            return
        panel_h, zoom_overflow, win_h = self._dock_sizes()
        scales = self.dock_bar._scales
        panel_w, _, _gsp, _pgsp, _rsm = self.dock_bar._compute_layout(
            list(scales) if scales else [1.0] * len(self.dock_bar._icon_slots())
        )
        pl = self.dock_bar._panel_left(panel_w)
        max_scale = max(scales) if scales else 1.0
        extra = min(
            zoom_overflow, int(self.dock_bar._base * max(0.0, max_scale - 1.0)) + 2
        )
        top = zoom_overflow - extra
        key = (pl, panel_w, top, win_h)
        if key == getattr(self, "_mask_key", None):
            return
        prev = getattr(self, "_mask_key", None)
        self._mask_key = key
        if prev is not None and (
            pl > prev[0] or pl + panel_w < prev[0] + prev[1] or top > prev[2]
        ):
            # Shrinking: the mask also clips painting, so repaint unmasked
            # first to clear pixels left outside the new region.
            self.clearMask()
            self.repaint()
        self.setMask(QRegion(pl, top, panel_w, win_h - top))

    def _set_strut(self, panel_h: int, geo):
        """Reserve panel_h pixels at screen bottom via _NET_WM_STRUT_PARTIAL."""
        try:
            from PyQt6.QtGui import QGuiApplication

            if QGuiApplication.platformName() != "xcb":
                return
            wid = int(self.winId())
            x0, x1 = geo.x(), geo.x() + geo.width() - 1
            subprocess.run(
                [
                    "xprop",
                    "-id",
                    str(wid),
                    "-f",
                    "_NET_WM_STRUT_PARTIAL",
                    "32x",
                    "-set",
                    "_NET_WM_STRUT_PARTIAL",
                    f"0, 0, 0, {panel_h}, 0, 0, 0, 0, 0, 0, {x0}, {x1}",
                ],
                timeout=2,
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except (OSError, subprocess.SubprocessError) as e:
            logger.debug(f"strut failed: {e}")

    def _on_running_apps_changed(self, apps: RunningAppsMap):
        # update_running_apps handles indicators and bounce-on-launch
        self.dock_bar.update_running_apps(apps)
        # Input region must be refreshed whenever the panel width changes
        # (running icons added/removed expand or shrink the panel).
        if self.layer_shell_active:
            self.update_input_region()

    def _init_auto_hide(self):
        if not self.config.auto_hide:
            return
        if self.layer_shell_active:
            QApplication.instance().installEventFilter(self)
            self._ls_slide(True)
            return
        panel_h, zoom_overflow, _ = self._dock_sizes()
        # Hide by sliding window down so only 2px visible
        self.hidden_pos = QPoint(self.x(), self.y() + panel_h + zoom_overflow - 2)
        self.shown_pos = self.pos()

        self.show_animation = QPropertyAnimation(self, b"pos")
        self.show_animation.setDuration(200)
        self.show_animation.setEasingCurve(QEasingCurve.Type.OutCubic)

        self.hide_animation = QPropertyAnimation(self, b"pos")
        self.hide_animation.setDuration(200)
        self.hide_animation.setEasingCurve(QEasingCurve.Type.InCubic)

        QApplication.instance().installEventFilter(self)

    # -- layer-shell auto-hide: panel slides inside the fixed-size surface --
    def _ls_sync_auto_hide(self):
        """Re-apply auto-hide state after layout/config changes."""
        anim = getattr(self, "_ls_anim", None)
        if anim is not None:
            anim.stop()
        if self.config.auto_hide:
            if self.auto_hide_state == "hidden":
                self.dock_bar.panel_y_offset = self._dock_sizes()[2] - 3
                self._ls_mask_strip = True
            elif not getattr(self, "_ls_armed", False):
                self._ls_armed = True
                QTimer.singleShot(2000, self._ls_initial_hide)
            if self.layer_shell_active:
                QApplication.instance().installEventFilter(self)
        else:
            self.auto_hide_state = "visible"
            self._ls_mask_strip = False

    def _ls_initial_hide(self):
        if self.config.auto_hide and self.auto_hide_state == "visible":
            self._ls_slide(True)

    def _ls_slide(self, hidden: bool):
        self.auto_hide_state = "hidden" if hidden else "visible"
        if hidden:
            self.dock_bar._reset_zoom()
        _, zoom_overflow, win_h = self._dock_sizes()
        target = win_h - 3 if hidden else zoom_overflow
        if not hidden:
            self._ls_mask_strip = False
            self.update_input_region()
        anim = getattr(self, "_ls_anim", None)
        if anim is not None:
            anim.stop()
        anim = QVariantAnimation(self)
        anim.setDuration(200)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.setStartValue(float(self.dock_bar.panel_y_offset))
        anim.setEndValue(float(target))
        anim.valueChanged.connect(self._ls_set_offset)

        def _done():
            if self.auto_hide_state == "hidden":
                self._ls_mask_strip = True
                self.update_input_region()

        anim.finished.connect(_done)
        self._ls_anim = anim
        anim.start()

    def _ls_set_offset(self, value):
        self.dock_bar.panel_y_offset = int(value)
        self.dock_bar.refresh_layout()

    def enterEvent(self, event):
        super().enterEvent(event)
        if self.layer_shell_active and self.config.auto_hide:
            self.hide_timer.stop()
            if self.auto_hide_state == "hidden":
                self._ls_slide(False)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        if (
            self.layer_shell_active
            and self.config.auto_hide
            and self.auto_hide_state == "visible"
        ):
            self.hide_timer.start(self.config.auto_hide_delay_ms)

    def eventFilter(self, obj, event):
        if not self.config.auto_hide:
            return False
        if self.layer_shell_active:
            et = event.type()
            if (
                et in (QEvent.Type.DragEnter, QEvent.Type.DragMove)
                and isinstance(obj, QWidget)
                and obj.window() is self
            ):
                self.hide_timer.stop()
                if self.auto_hide_state == "hidden":
                    self._ls_slide(False)
            elif (
                et in (QEvent.Type.DragLeave, QEvent.Type.Drop)
                and isinstance(obj, QWidget)
                and obj.window() is self
                and self.auto_hide_state == "visible"
            ):
                self.hide_timer.start(self.config.auto_hide_delay_ms)
            return False
        if event.type() == QEvent.Type.MouseMove:
            gp = (
                event.globalPosition().toPoint()
                if hasattr(event, "globalPosition")
                else event.globalPos()
            )
            lp = self.mapFromGlobal(gp)
            in_dock = self.rect().adjusted(-5, -5, 5, 5).contains(lp)
            if in_dock and self.auto_hide_state == "hidden":
                self._show_dock()
            elif not in_dock and self.auto_hide_state == "visible":
                self.hide_timer.start(self.config.auto_hide_delay_ms)
        return False

    def _show_dock(self):
        if self.auto_hide_state == "visible":
            return
        if (
            self.hide_animation
            and self.hide_animation.state() == QPropertyAnimation.State.Running
        ):
            self.hide_animation.stop()
        self.show_animation.setStartValue(self.pos())
        self.show_animation.setEndValue(self.shown_pos)
        self.show_animation.start()
        self.auto_hide_state = "visible"

    def start_hide_timer(self):
        self.hide_timer.start(self.config.auto_hide_delay_ms)

    def start_hide(self):
        if self.auto_hide_state == "hidden":
            return
        from . import overlay_popup

        if overlay_popup._current_popup is not None:
            # Context menu / folder view open: keep the dock, retry later.
            self.hide_timer.start(self.config.auto_hide_delay_ms)
            return
        if self.layer_shell_active:
            if self.config.auto_hide:
                self._ls_slide(True)
            return
        if (
            self.show_animation
            and self.show_animation.state() == QPropertyAnimation.State.Running
        ):
            self.show_animation.stop()
        self.hide_animation.setStartValue(self.pos())
        self.hide_animation.setEndValue(self.hidden_pos)
        self.hide_animation.start()
        self.auto_hide_state = "hidden"

    def local_to_screen(self, local_point: QPoint) -> QPoint:
        """Convert a point in dock-window-local coords to screen coords (no mapToGlobal)."""
        screen = self.screen() or QApplication.primaryScreen()
        if not screen:
            return local_point
        geo = screen.geometry()
        screen_w, screen_h = geo.width(), geo.height()
        _, _, win_h = self._dock_sizes()
        win_w = self.width()
        pos = self.config.position
        if pos == "bottom":
            origin_x, origin_y = 0, screen_h - win_h
        elif pos == "top" or pos == "left":
            origin_x, origin_y = 0, 0
        else:  # right
            origin_x, origin_y = screen_w - win_w, 0
        return QPoint(origin_x + local_point.x(), origin_y + local_point.y())

    def panel_top_in_screen(self) -> int:
        """Y coordinate (screen coords) of the un-zoomed panel top.

        Zoom is reset as soon as a menu / folder view opens, so popups anchor
        to the resting panel edge to stay attached to the dock.
        """
        screen = self.screen() or QApplication.primaryScreen()
        if not screen:
            return 0
        screen_h = screen.geometry().height()
        panel_h, _, _ = self._dock_sizes()
        return screen_h - panel_h

    def closeEvent(self, event):
        """Clean up resources when window closes.

        Note: KWin backend cleanup is handled in main.py's aboutToQuit handler
        to avoid double-cleanup and ensure proper cleanup order. We only clean
        up TaskManager here.
        """
        # TaskManager is a QThread, so it has wait()
        if self.task_manager is not None:
            self.task_manager.stop()
            self.task_manager.wait(5000)  # Wait up to 5 seconds

        # Don't call kwin_backend.stop() here - it's handled by main.py's
        # aboutToQuit signal to avoid calling it multiple times

        super().closeEvent(event)

    def _save_config_internal(self, config=None) -> bool:
        """Save config with _saving_config flag set to suppress the reload loop.

        Sets the flag before writing so the QFileSystemWatcher callback ignores
        the resulting file-change event, then clears it in a finally block.
        """
        from .config import save_config

        cfg = config if config is not None else self.config
        self._saving_config = True
        try:
            return save_config(cfg)
        finally:
            self._saving_config = False

    def _persist(self, config=None) -> bool:
        """Persist the current config to disk, suppressing the reload loop.

        Convenience wrapper around ``_save_config_internal`` with uniform
        naming so call sites across the codebase can use a single name.
        ``config`` defaults to ``self.config`` when not supplied.
        """
        return self._save_config_internal(config)
