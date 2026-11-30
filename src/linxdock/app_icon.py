"""App icon widget."""

import logging
import shlex
import subprocess
from subprocess import SubprocessError

from PyQt6.QtCore import QEasingCurve, QMimeData, QPropertyAnimation, QRect, QSize, Qt
from PyQt6.QtGui import QBrush, QColor, QDrag, QPainter
from PyQt6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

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
        self.zoom_animation = None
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
        """Create icon button and labels."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        # Icon button
        self.icon_button = QPushButton()
        self.icon_button.setObjectName("IconButton")
        self.icon_button.setFlat(True)
        self.icon_button.setFixedSize(self.config.icon_size, self.config.icon_size)

        # Load icon
        icon = get_icon(self.app_entry.icon_name, self.config.icon_size)
        self.icon_button.setIcon(icon)
        self.icon_button.setIconSize(
            QSize(self.config.icon_size - 8, self.config.icon_size - 8)
        )

        # Connect click
        self.icon_button.clicked.connect(self.launch_app)

        # Tooltip
        self.icon_button.setToolTip(self.app_entry.name)

        layout.addWidget(self.icon_button)

        # Set fixed size for AppIcon to accommodate max zoom
        # This prevents layout changes during zoom animation
        max_zoom_size = int(self.base_size * self.config.zoom_factor)
        padding = 8  # Extra padding to ensure button doesn't clip at max zoom
        
        # Account for label height if labels are shown
        label_height = 0
        if self.config.show_labels:
            # Estimate label height: font size + spacing + margin
            label_height = self.config.label_font_size + 4  # 2px spacing + 2px margin
        
        # Widget dimensions ensure button can zoom without clipping
        # and label (if present) has space below
        widget_width = max_zoom_size + padding
        widget_height = max_zoom_size + padding + label_height
        self.setFixedSize(widget_width, widget_height)
        
        logger.debug(
            f"AppIcon fixed size: {widget_width}x{widget_height} "
            f"(max_zoom={max_zoom_size}, padding={padding}, label_height={label_height})"
        )

        # App label (optional, based on config)
        if self.config.show_labels:
            self.app_label = QLabel(self.app_entry.name[:10])  # Truncate
            self.app_label.setObjectName("AppLabel")
            self.app_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.app_label.setStyleSheet(
                f"color: white; font-size: {self.config.label_font_size}px;"
            )
            layout.addWidget(self.app_label)

        logger.debug(f"AppIcon created for {self.app_entry.name}")

    def launch_app(self):
        """Launch the application."""
        if not self.app_entry.exec_cmd:
            logger.warning(f"No Exec command for {self.app_entry.name}")
            return

        # Remove field codes (%f, %F, %u, %U, etc.) - simple approach
        cmd = self.app_entry.exec_cmd
        for field_code in [" %f", " %F", " %u", " %U", " %i", " %c", " %k"]:
            cmd = cmd.replace(field_code, "")

        try:
            # Launch without shell (safer)
            subprocess.Popen(shlex.split(cmd))
            logger.info(f"Launched {self.app_entry.name}: {cmd}")
        except (SubprocessError, OSError) as e:
            logger.error(f"Failed to launch {self.app_entry.name}: {e}")

    def set_zoom_scale(self, scale: float):
        """Set zoom scale with smooth animation.

        Args:
            scale: Scale factor (1.0 = normal, 1.5 = 50% larger)
        """
        if abs(self.current_scale - scale) < 0.01:
            return  # No significant change

        self.current_scale = scale
        new_size = int(self.base_size * scale)

        # Guard: Verify widget dimensions haven't changed unexpectedly
        # If Qt's layout overrode our fixed size, center point would shift
        expected_width = self.minimumWidth() if self.minimumWidth() > 0 else self.width()
        expected_height = self.minimumHeight() if self.minimumHeight() > 0 else self.height()
        
        if abs(self.width() - expected_width) > 2 or abs(self.height() - expected_height) > 2:
            logger.warning(
                f"AppIcon size changed unexpectedly: "
                f"expected {expected_width}x{expected_height}, "
                f"got {self.width()}x{self.height()}"
            )

        # Compute button position from fixed center of AppIcon widget
        # This prevents drift from accumulated geometry changes
        # Use integer division for consistency across zoom cycles
        widget_center_x = self.width() // 2
        widget_center_y = self.height() // 2
        
        # For odd widget dimensions, integer division causes 0.5px truncation
        # This is acceptable and consistent - button will always return to same position
        new_x = widget_center_x - new_size // 2
        new_y = widget_center_y - new_size // 2

        # Animate icon button size
        if (
            self.zoom_animation
            and self.zoom_animation.state() == QPropertyAnimation.State.Running
        ):
            self.zoom_animation.stop()

        current_rect = self.icon_button.geometry()
        new_rect = QRect(new_x, new_y, new_size, new_size)

        self.zoom_animation = QPropertyAnimation(self.icon_button, b"geometry")
        self.zoom_animation.setDuration(150)
        self.zoom_animation.setStartValue(current_rect)
        self.zoom_animation.setEndValue(new_rect)
        self.zoom_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.zoom_animation.start()

        # Also update icon size
        icon_size_px = new_size - 8
        self.icon_button.setIconSize(QSize(icon_size_px, icon_size_px))

    def start_bounce(self):
        """Start bounce animation."""
        from .animations import create_bounce_animation

        if (
            self.bounce_animation
            and self.bounce_animation.state() == QPropertyAnimation.State.Running
        ):
            return  # Already bouncing

        self.bounce_animation = create_bounce_animation(self, height=20)
        self.bounce_animation.start()
        logger.debug(f"Started bounce animation for {self.app_entry.name}")

    def stop_bounce(self):
        """Stop bounce animation and restore position."""
        if self.bounce_animation:
            self.bounce_animation.stop()
            self.bounce_animation = None

    def set_badge_count(self, count: int):
        """Set badge count.

        Args:
            count: Badge count (0 to hide)
        """
        self.badge_count = count
        self.app_entry.badge_count = count
        self.update()
        logger.debug(f"Badge count set to {count} for {self.app_entry.name}")

    def set_progress(self, progress: float):
        """Set progress bar value.

        Args:
            progress: Progress 0.0-1.0 (-1.0 to hide)
        """
        self.progress = progress
        self.app_entry.progress = progress
        self.update()
        logger.debug(f"Progress set to {progress} for {self.app_entry.name}")

    def show_preview(self):
        """Show window preview tooltip."""
        if not self.app_entry.is_running or not self.app_entry.window_ids:
            return

        from .window_preview import WindowPreview

        # Get first window ID
        window_id = self.app_entry.window_ids[0]

        # Create preview widget
        self.preview_widget = WindowPreview(window_id, self.app_entry.name, self.config)

        # Position above icon
        icon_global_pos = self.mapToGlobal(self.rect().center())
        preview_x = icon_global_pos.x() - self.preview_widget.width() // 2
        preview_y = icon_global_pos.y() - self.preview_widget.height() - 20

        self.preview_widget.move(preview_x, preview_y)
        self.preview_widget.show()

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
            return  # Only pinned icons can be dragged to reorder

        if not (event.buttons() & Qt.MouseButton.LeftButton):
            return

        if not self.drag_start_pos:
            return

        # Check if drag threshold exceeded (5 pixels)
        if (event.pos() - self.drag_start_pos).manhattanLength() < 5:
            return

        # Start drag operation
        drag = QDrag(self)
        mime_data = QMimeData()
        mime_data.setData(
            "application/x-linxdock-reorder",
            self.app_entry.desktop_path.encode("utf-8"),
        )
        drag.setMimeData(mime_data)

        # Set drag pixmap (icon image)
        pixmap = self.icon_button.grab()
        drag.setPixmap(pixmap)
        drag.setHotSpot(pixmap.rect().center())

        logger.info(f"Starting drag for {self.app_entry.name}")
        drag.exec(Qt.DropAction.MoveAction)

    def mouseReleaseEvent(self, event):
        """Handle mouse clicks."""
        if event.button() == Qt.MouseButton.RightButton:
            # Right-click: show context menu (Phase 2 T5)
            from .context_menu import create_icon_context_menu

            menu = create_icon_context_menu(self, self)
            menu.exec(event.globalPosition().toPoint())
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
        """Custom paint for running indicator, badge, and progress."""
        super().paintEvent(event)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Draw running dot if app is running
        if self.app_entry.is_running:
            # Dot position (centered below icon)
            dot_x = self.width() // 2 - 2
            dot_y = self.height() - 6

            # Draw dot
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(255, 255, 255, 204)))
            painter.drawEllipse(dot_x, dot_y, 4, 4)

        # Draw badge if count > 0
        if self.badge_count > 0:
            # Badge position (top-right of icon button)
            icon_rect = self.icon_button.geometry()
            badge_x = icon_rect.right() - 9  # Center of 18px circle
            badge_y = icon_rect.top() + 9

            # Draw badge background (red circle)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(243, 139, 168)))  # Catppuccin red
            painter.drawEllipse(badge_x - 9, badge_y - 9, 18, 18)

            # Draw badge text
            badge_text = str(self.badge_count) if self.badge_count < 100 else "99+"
            painter.setPen(QColor(255, 255, 255))
            font = painter.font()
            font.setPixelSize(9)
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(
                badge_x - 9,
                badge_y - 9,
                18,
                18,
                Qt.AlignmentFlag.AlignCenter,
                badge_text,
            )

        # Draw progress bar if progress >= 0
        if self.progress >= 0.0:
            # Progress bar position (bottom of icon button)
            icon_rect = self.icon_button.geometry()
            bar_x = icon_rect.left() + 2
            bar_y = icon_rect.bottom() - 5
            bar_width = icon_rect.width() - 4
            bar_height = 3

            # Draw background
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(60, 60, 80)))
            painter.drawRoundedRect(bar_x, bar_y, bar_width, bar_height, 1.5, 1.5)

            # Draw filled portion
            fill_width = int(bar_width * self.progress)
            if fill_width > 0:
                painter.setBrush(QBrush(QColor(166, 227, 161)))  # Catppuccin green
                painter.drawRoundedRect(bar_x, bar_y, fill_width, bar_height, 1.5, 1.5)
