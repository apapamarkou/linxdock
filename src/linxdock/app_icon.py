"""App icon widget."""

import logging
import shlex
import subprocess

from PyQt6.QtCore import QMimeData, QPropertyAnimation, QSize, Qt, pyqtProperty
from PyQt6.QtGui import QDrag
from PyQt6.QtWidgets import QWidget

from .config import DockConfig
from .desktop_entry import AppEntry
from .icon_theme import get_icon

logger = logging.getLogger(__name__)


class AppIcon(QWidget):
    """Single application icon widget (hit-test area; painted by DockBar)."""

    def __init__(self, app: AppEntry, config: DockConfig):
        super().__init__()
        self.app_entry = app
        self.config = config
        self.setObjectName("AppIcon")

        # Drag state
        self.drag_start_pos = None

        # Animation state
        self.bounce_animation = None
        self.base_size = config.icon_size
        self.current_scale = 1.0
        self._bounce_offset = 0.0

        # Poof (drag-to-unpin) animation state
        self._poof_progress = 0.0
        self.poof_animation = None

        # Window preview state
        self._preview_visible = False
        from PyQt6.QtCore import QTimer

        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.timeout.connect(self.show_preview)

        # Grace-period after showing a preview — suppresses spurious leave events
        # caused by the Wayland compositor repositioning the dock surface when the
        # overlay window appears.
        self._preview_grace_timer = QTimer(self)
        self._preview_grace_timer.setSingleShot(True)
        self._preview_grace_timer.setInterval(600)
        self._in_preview_grace = False
        self._preview_grace_timer.timeout.connect(self._end_preview_grace)

        # Badge and progress state
        self.badge_count = app.badge_count
        self.progress = app.progress

        self.setup_ui()

    # ------------------------------------------------------------------ #
    #  Bounce offset (animated by create_bounce_animation, painted by DockBar)
    # ------------------------------------------------------------------ #

    @pyqtProperty(float)
    def bounceOffset(self) -> float:
        return self._bounce_offset

    @bounceOffset.setter
    def bounceOffset(self, value: float):
        self._bounce_offset = value
        # Repaint the parent, which draws us
        dock = self._dock_bar()
        if dock is not None:
            dock.update()

    # ------------------------------------------------------------------ #
    #  Poof progress (animated during drag-outside-dock removal)
    # ------------------------------------------------------------------ #

    @pyqtProperty(float)
    def poofProgress(self) -> float:
        return self._poof_progress

    @poofProgress.setter
    def poofProgress(self, value: float):
        self._poof_progress = value
        dock = self._dock_bar()
        if dock is not None:
            dock.update()

    def _dock_bar(self):
        """Return the DockBar ancestor (self or parent)."""
        if self.objectName() == "DockBar":
            return self
        p = self.parent()
        while p is not None:
            if hasattr(p, "_icon_slots"):
                return p
            p = p.parent()
        return None

    def setup_ui(self):
        """Load pixmap; widget is a transparent hit-test area."""
        icon = get_icon(self.app_entry.icon_name, self.config.icon_size)
        self._pixmap = icon.pixmap(QSize(self.config.icon_size, self.config.icon_size))
        # Do NOT call setToolTip here — Qt's built-in tooltip fires mid-widget and
        # doesn't respect our synthetic-leave suppression, causing it to appear in
        # the wrong position and get stuck on screen after the cursor leaves.
        # App names are shown in the window-preview overlay instead.
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setFixedSize(self.base_size, self.base_size)
        logger.debug(f"AppIcon created for {self.app_entry.name}")

    def set_zoom_scale(self, scale: float):
        """Set zoom scale and trigger parent DockBar repaint."""
        if abs(self.current_scale - scale) < 0.01:
            return
        self.current_scale = scale
        # Parent DockBar paints us, so repaint the parent
        if self.parent():
            self.parent().update()

    def launch_app(self, files: list[str] | None = None):
        """Launch the application, optionally with files."""
        from .desktop_entry import launch_desktop_file

        logger.info(f"Launching {self.app_entry.name}")

        success = launch_desktop_file(self.app_entry.desktop_path, files)

        if not success:
            logger.warning("GIO launch failed, trying fallback method")
            self._launch_fallback()

        if success and self.config.bounce_on_launch:
            self.start_bounce()

    def _launch_fallback(self):
        """Fallback launch using manual field-code expansion (no GIO required)."""
        from .desktop_entry import launch_desktop_file_manual

        desktop_path = self.app_entry.desktop_path
        if desktop_path:
            success = launch_desktop_file_manual(desktop_path)
            if success:
                return

        # Last-resort: strip field codes and exec directly
        exec_cmd = self.app_entry.exec_cmd
        for code in [
            "%f",
            "%F",
            "%u",
            "%U",
            "%d",
            "%D",
            "%n",
            "%N",
            "%i",
            "%c",
            "%k",
            "%v",
        ]:
            exec_cmd = exec_cmd.replace(f" {code}", "")
            exec_cmd = exec_cmd.replace(code, "")

        try:
            args = shlex.split(exec_cmd)
            subprocess.Popen(
                args,
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            logger.info(f"Launched via fallback: {args[0]}")
        except (OSError, subprocess.SubprocessError) as e:
            logger.error(f"Fallback launch failed: {e}")

    def start_bounce(self):
        """Start bounce animation."""
        from .animations import create_bounce_animation

        if (
            self.bounce_animation
            and self.bounce_animation.state() == QPropertyAnimation.State.Running
        ):
            return

        self.bounce_animation = create_bounce_animation(self, height=35)
        self.bounce_animation.start()
        logger.debug(f"Started bounce animation for {self.app_entry.name}")

    def stop_bounce(self):
        """Stop bounce animation and restore offset."""
        if self.bounce_animation:
            self.bounce_animation.stop()
            self.bounce_animation = None
        self._bounce_offset = 0.0
        dock = self._dock_bar()
        if dock is not None:
            dock.update()

    def set_badge_count(self, count: int):
        self.badge_count = count
        self.app_entry.badge_count = count
        if self.parent():
            self.parent().update()
        logger.debug(f"Badge count set to {count} for {self.app_entry.name}")

    def set_progress(self, progress: float):
        self.progress = progress
        self.app_entry.progress = progress
        if self.parent():
            self.parent().update()
        logger.debug(f"Progress set to {progress} for {self.app_entry.name}")

    # ------------------------------------------------------------------ #
    #  Window click behaviour (activate / cycle / minimize)
    # ------------------------------------------------------------------ #

    def activate_or_minimize(self):
        """Left-click behaviour for a running app.

        - click_to_minimize enabled and the app's active window is focused → minimize
        - multiple windows → cycle to the next one
        - otherwise → activate the first window
        """
        logger.info(f"activate_or_minimize called for {self.app_entry.name}")
        from . import window_control

        wids = list(self.app_entry.window_ids)
        if not wids:
            logger.warning(
                f"activate_or_minimize: no window IDs for {self.app_entry.name}"
            )
            return

        logger.info(
            f"activate_or_minimize: {self.app_entry.name} has {len(wids)} windows: {wids}"
        )

        active = window_control.get_active_window_id()
        logger.info(f"activate_or_minimize: active window is {active}")

        ids = [str(w) for w in wids]
        if len(wids) == 1:
            if (
                self.config.click_to_minimize
                and active is not None
                and ids[0] == str(active)
            ):
                window_control.minimize_window(active)
                return
            target = wids[0]
        else:
            cur = -1
            if active is not None and str(active) in ids:
                cur = ids.index(str(active))
            elif getattr(self, "_last_cycle_id", None) in ids:
                cur = ids.index(self._last_cycle_id)
            target = wids[(cur + 1) % len(wids)]
            self._last_cycle_id = str(target)

        logger.info(f"activate_or_minimize: calling activate_window({target})")
        window_control.activate_window(target)

    def close_all_windows(self):
        """Close every window of this app."""
        from . import window_control

        for wid in self.app_entry.window_ids:
            window_control.close_window(wid)
        logger.info(
            f"Closed {len(self.app_entry.window_ids)} windows of {self.app_entry.name}"
        )

    # ------------------------------------------------------------------ #
    #  Window preview
    # ------------------------------------------------------------------ #

    def show_preview(self):
        """Mark preview as active — DockBar will paint the label on its next update."""
        if not self.app_entry.is_running or not self.app_entry.window_ids:
            return

        self._preview_visible = True

        dock = self._dock_bar()
        if dock is not None:
            dock.update()

        # Arm grace period — suppress leave events for the next 600ms while the
        # Wayland compositor settles.
        self._in_preview_grace = True
        self._preview_grace_timer.start()

    def hide_preview(self):
        """Hide the preview label."""
        if self._preview_visible:
            self._preview_visible = False
            dock = self._dock_bar()
            if dock is not None:
                dock.update()

    def _end_preview_grace(self):
        self._in_preview_grace = False
        logger.info("preview grace period ended for %s", self.app_entry.name)
        # If the cursor left while the grace period was running the leave was
        # suppressed.  Now that grace has expired, check whether the cursor is
        # still over this icon and hide the preview if it isn't.
        from PyQt6.QtCore import QPoint, QRect
        from PyQt6.QtGui import QCursor

        global_cursor = QCursor.pos()
        icon_global_rect = QRect(self.mapToGlobal(QPoint(0, 0)), self.size())
        if not icon_global_rect.contains(global_cursor):
            logger.info(
                "preview grace ended and cursor is gone — hiding preview for %s",
                self.app_entry.name,
            )
            self.preview_timer.stop()
            self.hide_preview()

    # ------------------------------------------------------------------ #
    #  Mouse handling
    # ------------------------------------------------------------------ #

    def mousePressEvent(self, event):
        """Record press position for drag initiation (handled in mouseMoveEvent)."""
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_start_pos = event.pos()
        super().mousePressEvent(event)

    def _forward_zoom(self, pos):
        """Forward a local mouse position to the DockBar zoom engine."""
        dock = self._dock_bar()
        if dock is not None and hasattr(dock, "_apply_zoom"):
            dock._apply_zoom(self.mapToGlobal(pos).x())

    def mouseMoveEvent(self, event):
        """Handle mouse move: zoom tracking while hovering, drag initiation."""
        # Always track zoom while the cursor is over the icon
        self._forward_zoom(event.pos())

        if not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        if not self.drag_start_pos:
            return
        if (event.pos() - self.drag_start_pos).manhattanLength() < 5:
            return

        # Pinned icons are reordered; unpinned running icons are dragged to pin.
        if self.app_entry.is_pinned:
            mime_type = "application/x-linxdock-reorder"
        else:
            mime_type = "application/x-linxdock-pin"

        drag = QDrag(self)
        mime_data = QMimeData()
        mime_data.setData(mime_type, self.app_entry.desktop_path.encode("utf-8"))
        drag.setMimeData(mime_data)
        pixmap = self._pixmap
        drag.setPixmap(pixmap)
        drag.setHotSpot(pixmap.rect().center())
        logger.info(f"Starting drag for {self.app_entry.name} (mime={mime_type})")

        # Reset the dock's "drag left" flag before the drag starts so a stale
        # value from a previous drag cannot trigger an accidental unpin.
        dock = self._dock_bar()
        if dock is not None:
            dock._drag_left_dock_path = None

        drag.exec(Qt.DropAction.MoveAction | Qt.DropAction.CopyAction)

        # ---- Drag-outside-dock: unpin (with optional poof) ----
        # We use the dock's _drag_left_dock_path flag rather than the return
        # value of drag.exec() because on Wayland the compositor may return
        # MoveAction even when the drop lands on the desktop (not the dock).
        # dragLeaveEvent on DockBar sets the flag when the cursor leaves the
        # dock surface; dropEvent on DockBar clears it when a drop lands inside.
        # A drop accepted inside the dock (dropEvent) clears the flag, so the
        # flag is only consumed when the drop was not accepted.
        if (
            self.app_entry.is_pinned
            and dock is not None
            and dock._drag_left_dock_path == self.app_entry.desktop_path
        ):
            dock._drag_left_dock_path = None  # consume
            self._handle_drag_outside_dock()

    def _handle_drag_outside_dock(self):
        """Called when a pinned icon was dragged and released outside the dock.

        If the app is running: silently unpin (the icon stays as a running dot).
        If the app is not running: play a macOS-style poof animation, then unpin.
        """
        dock = self._dock_bar()
        if dock is None:
            return

        logger.info(
            f"Drag-to-unpin: {self.app_entry.name} "
            f"(running={self.app_entry.is_running})"
        )

        if self.app_entry.is_running:
            # App is open — just unpin silently; the running icon remains.
            dock.unpin_app(self.app_entry.desktop_path)
        else:
            # App is closed — show fog poof then unpin.
            self._play_poof(dock)

    def _play_poof(self, dock):
        """Start the poof animation; unpin when it finishes."""
        from .animations import create_poof_animation

        desktop_path = self.app_entry.desktop_path  # capture before widget is rebuilt

        anim = create_poof_animation(self)

        def _on_finished():
            self._poof_progress = 0.0
            self.poof_animation = None
            dock.unpin_app(desktop_path)

        anim.finished.connect(_on_finished)
        self.poof_animation = anim
        anim.start()
        logger.info(f"Poof animation started for {self.app_entry.name}")

    def mouseReleaseEvent(self, event):
        """Fallback handler — primary click handling is done in DockBar.mouseReleaseEvent."""
        super().mouseReleaseEvent(event)

    def enterEvent(self, event):
        """Handle mouse enter for zoom and preview."""
        super().enterEvent(event)
        # Zoom is handled by parent DockBar
        if self.parent() and hasattr(self.parent(), "handle_icon_hover"):
            self.parent().handle_icon_hover(self)

        # Start preview timer if app is running and no preview is already visible
        if self.app_entry.is_running and self.app_entry.window_ids:
            if not self._preview_visible and not self.preview_timer.isActive():
                logger.info(
                    "enterEvent: starting preview_timer for %s", self.app_entry.name
                )
                self.preview_timer.start(500)  # 500ms delay
            else:
                logger.info(
                    "enterEvent: skipping timer start for %s (visible=%s, timer_active=%s)",
                    self.app_entry.name,
                    self._preview_visible,
                    self.preview_timer.isActive(),
                )

    def leaveEvent(self, event):
        """Handle mouse leave to reset zoom and hide preview."""
        super().leaveEvent(event)

        # Suppress leave events that arrive within the grace period after showing
        # a preview — the Wayland compositor shifts the dock surface when the
        # overlay window appears, which causes a spurious genuine-looking leave.
        if self._in_preview_grace:
            logger.info(
                "leaveEvent: inside grace period, suppressing for %s",
                self.app_entry.name,
            )
            return

        # If the cursor is still physically over this icon the leave was synthetic —
        # most likely caused by our own OverlayPopup appearing on top.  In that case
        # we must NOT cancel the timer or destroy the preview, otherwise we enter a
        # 500ms reset loop where: popup opens → leave fires → popup destroyed →
        # enter fires → popup opens → …
        from PyQt6.QtCore import QPoint, QRect
        from PyQt6.QtGui import QCursor

        global_cursor = QCursor.pos()
        icon_global_rect = QRect(self.mapToGlobal(QPoint(0, 0)), self.size())
        if icon_global_rect.contains(global_cursor):
            logger.info(
                "leaveEvent: cursor still over icon, treating as synthetic leave — ignoring"
            )
            return  # cursor is still over us; ignore this synthetic leave

        logger.info("leaveEvent: genuine leave for %s", self.app_entry.name)
        # Do NOT call handle_icon_leave here — DockBar.mouseMoveEvent and
        # DockBar.leaveEvent already manage zoom tracking and reset.  Calling
        # handle_icon_leave causes a spurious _reset_zoom → _apply_zoom one-frame
        # flicker each time the cursor crosses from one icon to the next.

        # Cancel any running grace timer — the leave is real, so the grace
        # period is no longer needed and must not fire after we hide the preview.
        if self._preview_grace_timer.isActive():
            self._preview_grace_timer.stop()
        self._in_preview_grace = False

        # Cancel preview timer and hide preview
        self.preview_timer.stop()
        self.hide_preview()

    # ------------------------------------------------------------------ #
    #  External file drop (Req 6.1 – 6.4)
    # ------------------------------------------------------------------ #

    def dragEnterEvent(self, event):
        """Accept external text/uri-list drops carrying local files."""
        mime = event.mimeData()
        # Only accept external drops — ignore internal linxdock DnD formats so
        # the DockBar reorder/pin handlers remain in control for those.
        if (
            mime.hasUrls()
            and not mime.hasFormat("application/x-linxdock-reorder")
            and not mime.hasFormat("application/x-linxdock-pin")
            and not mime.hasFormat("application/x-linxdock-folder")
            and not mime.hasFormat("application/x-linxpad-desktop-path")
        ):
            local_paths = [
                url.toLocalFile() for url in mime.urls() if url.isLocalFile()
            ]
            if local_paths and not any(p.endswith(".desktop") for p in local_paths):
                event.acceptProposedAction()
                return
        event.ignore()

    def dragLeaveEvent(self, event):  # noqa: N802
        """Pass through — no visual state to clear on AppIcon."""
        event.accept()

    def dropEvent(self, event):  # noqa: N802
        """Launch the app with the dropped local file paths (Req 6.1–6.3)."""
        mime = event.mimeData()
        if not mime.hasUrls():
            event.ignore()
            return
        # Filter to local files only (Req 6.3)
        local_paths = [url.toLocalFile() for url in mime.urls() if url.isLocalFile()]
        if not local_paths:
            event.ignore()
            return
        logger.info(f"External file drop on {self.app_entry.name}: {local_paths}")
        self.launch_app(files=local_paths)
        event.acceptProposedAction()

    def paintEvent(self, event):
        """No-op: DockBar paints us directly."""
