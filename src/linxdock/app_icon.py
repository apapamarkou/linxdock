"""App icon widget."""

import logging
import os
import shlex
import subprocess
from subprocess import SubprocessError

from PyQt6.QtCore import QMimeData, QPropertyAnimation, QSize, Qt
from PyQt6.QtGui import QDrag, QPainter
from PyQt6.QtWidgets import QWidget

from .config import DockConfig
from .desktop_entry import AppEntry
from .icon_theme import get_icon

logger = logging.getLogger(__name__)


class AppIcon(QWidget):
    """Single application icon widget."""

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

        # Window preview state
        self.preview_widget = None
        from PyQt6.QtCore import QTimer
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.timeout.connect(self.show_preview)

        # Badge and progress state
        self.badge_count = app.badge_count
        self.progress = app.progress

        self.setup_ui()

    def setup_ui(self):
        """Load pixmap; widget is a transparent hit-test area."""
        icon = get_icon(self.app_entry.icon_name, self.config.icon_size)
        self._pixmap = icon.pixmap(QSize(self.config.icon_size, self.config.icon_size))
        self.setToolTip(self.app_entry.name)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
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

    def launch_app(self):
        """Launch the application."""
        if not self.app_entry.exec_cmd:
            logger.warning(f"No Exec command for {self.app_entry.name}")
            return
        cmd = self.app_entry.exec_cmd
        for field_code in [" %f", " %F", " %u", " %U", " %i", " %c", " %k"]:
            cmd = cmd.replace(field_code, "")
        try:
            env = os.environ.copy()
            env.pop("QT_WAYLAND_SHELL_INTEGRATION", None)
            subprocess.Popen(shlex.split(cmd), env=env)
            logger.info(f"Launched {self.app_entry.name}: {cmd}")
        except (SubprocessError, OSError) as e:
            logger.error(f"Failed to launch {self.app_entry.name}: {e}")

    def start_bounce(self):
        """Start bounce animation."""
        from .animations import create_bounce_animation

        if (
            self.bounce_animation
            and self.bounce_animation.state() == QPropertyAnimation.State.Running
        ):
            return

        self.bounce_animation = create_bounce_animation(self, height=20)
        self.bounce_animation.start()
        logger.debug(f"Started bounce animation for {self.app_entry.name}")

    def stop_bounce(self):
        """Stop bounce animation and restore position."""
        if self.bounce_animation:
            self.bounce_animation.stop()
            self.bounce_animation = None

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

    def show_preview(self):
        """Show window preview tooltip."""
        if not self.app_entry.is_running or not self.app_entry.window_ids:
            return

        from .layer_shell import layer_shell_active
        from .window_preview import WindowPreview

        window_id = self.app_entry.window_ids[0]
        preview = WindowPreview(window_id, self.app_entry.name, self.config)

        if layer_shell_active():
            from .overlay_popup import OverlayPopup
            dock_window = self.window()
            anchor = dock_window.local_to_screen(self.mapTo(dock_window, self.rect().center()))
            screen = self.screen()
            self.preview_widget = OverlayPopup(
                preview, anchor, screen, placement="above", is_preview=True,
                dock_window=dock_window
            )
            logger.info("overlay popup: window preview")
        else:
            self.preview_widget = preview
            icon_global_pos = self.mapToGlobal(self.rect().center())
            preview_x = icon_global_pos.x() - preview.width() // 2
            preview_y = icon_global_pos.y() - preview.height() - 20
            preview.move(preview_x, preview_y)
            preview.show()
            logger.info("native popup: window preview")

        logger.debug(f"Showing preview for {self.app_entry.name}")

    def hide_preview(self):
        """Hide window preview."""
        if self.preview_widget:
            self.preview_widget.hide()
            self.preview_widget.deleteLater()
            self.preview_widget = None

    def mousePressEvent(self, event):
        """Handle mouse press for drag start."""
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_start_pos = event.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        """Handle mouse move for drag initiation."""
        if not self.app_entry.is_pinned:
            return
        if not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        if not self.drag_start_pos:
            return
        if (event.pos() - self.drag_start_pos).manhattanLength() < 5:
            return

        drag = QDrag(self)
        mime_data = QMimeData()
        mime_data.setData(
            "application/x-linxdock-reorder",
            self.app_entry.desktop_path.encode("utf-8"),
        )
        drag.setMimeData(mime_data)
        pixmap = self._pixmap
        drag.setPixmap(pixmap)
        drag.setHotSpot(pixmap.rect().center())
        logger.info(f"Starting drag for {self.app_entry.name}")
        drag.exec(Qt.DropAction.MoveAction)

    def mouseReleaseEvent(self, event):
        """Handle mouse clicks."""
        if event.button() == Qt.MouseButton.RightButton:
            from .context_menu import create_icon_context_menu
            menu = create_icon_context_menu(self, self)
            if menu is not None:  # None on Wayland (overlay shown directly)
                menu.exec(event.globalPosition().toPoint())
        elif event.button() == Qt.MouseButton.LeftButton:
            if self.app_entry.is_running and self.app_entry.window_ids:
                from . import window_control
                window_control.activate_window(self.app_entry.window_ids[0])
            else:
                self.launch_app()
        else:
            super().mouseReleaseEvent(event)

    def enterEvent(self, event):
        """Handle mouse enter for zoom and preview."""
        super().enterEvent(event)
        # Zoom is handled by parent DockBar
        if self.parent() and hasattr(self.parent(), "handle_icon_hover"):
            self.parent().handle_icon_hover(self)

        # Start preview timer if app is running
        if self.app_entry.is_running and self.app_entry.window_ids:
            self.preview_timer.start(500)  # 500ms delay

    def leaveEvent(self, event):
        """Handle mouse leave to reset zoom and hide preview."""
        super().leaveEvent(event)
        if self.parent() and hasattr(self.parent(), "handle_icon_leave"):
            self.parent().handle_icon_leave(self)

        # Cancel preview timer
        self.preview_timer.stop()

        # Hide preview if visible
        if self.preview_widget:
            self.preview_widget.hide()
            self.preview_widget.deleteLater()
            self.preview_widget = None

    def paintEvent(self, event):
        """No-op: DockBar paints us directly."""
        pass
