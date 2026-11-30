"""Main dock window."""

import logging

from PyQt6.QtCore import QEasingCurve, QEvent, QPoint, QPropertyAnimation, Qt, QTimer
from PyQt6.QtGui import QScreen
from PyQt6.QtWidgets import QApplication, QMainWindow

from .config import DockConfig
from .dbus_service import register_dbus_service
from .dock_bar import DockBar
from .task_manager import TaskManager

try:
    import dbus
    HAS_DBUS = True
except ImportError:
    HAS_DBUS = False

logger = logging.getLogger(__name__)


class DockWindow(QMainWindow):
    """Main dock window (frameless, always-on-top, transparent)."""

    def __init__(self, config: DockConfig):
        super().__init__()
        self.config = config
        self.setup_window()
        self.setup_ui()
        # Note: position_dock() is called in showEvent after window is fully realized

        # Auto-hide setup (but don't start hidden)
        self.auto_hide_state = "visible"  # 'visible' | 'hidden'
        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.start_hide)
        self.show_animation = None
        self.hide_animation = None

        # Setup auto-hide animations (but don't activate yet)
        if self.config.auto_hide:
            self.setup_auto_hide()
            # Start visible, only hide after delay
            QTimer.singleShot(2000, lambda: self.start_hide_timer() if self.config.auto_hide else None)

        # Start task manager
        self.task_manager = TaskManager(self)
        self.task_manager.running_apps_changed.connect(self.handle_running_apps_changed)
        self.task_manager.start()
        logger.info("Task manager started")

        # Register D-Bus service
        self.dbus_service = register_dbus_service(self.dock_bar)
        if self.dbus_service:
            # Emit DockReady signal
            try:
                self.dbus_service.DockReady()
            except dbus.exceptions.DBusException as e:
                logger.error(f"Failed to emit DockReady: {e}")

        # Monitor screen geometry changes
        if self.screen():
            self.screen().geometryChanged.connect(self.handle_screen_geometry_changed)
            logger.info("Connected to screen geometry change signal")

    def setup_window(self):
        """Configure window flags and attributes."""
        from PyQt6.QtGui import QGuiApplication
        
        # Detect platform
        platform = QGuiApplication.platformName()
        is_wayland = platform == "wayland"
        logger.info(f"Detected platform: {platform}")
        
        # Base flags for both platforms
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool  # Don't show in taskbar
        )
        
        # Platform-specific flags
        if is_wayland:
            # On Wayland, use ToolTip type for edge positioning
            # Popup would work but may steal focus
            flags |= Qt.WindowType.ToolTip
            logger.info("Using Wayland-compatible window flags (ToolTip)")
        else:
            # On X11, use bypass hint for dock behavior
            flags |= Qt.WindowType.X11BypassWindowManagerHint
            logger.info("Using X11 window flags (BypassWindowManagerHint)")
        
        self.setWindowFlags(flags)

        # Transparent background (same for both platforms)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

        # Set window opacity
        self.setWindowOpacity(self.config.transparency)

        logger.info("Window flags and attributes set")

    def setup_ui(self):
        """Create dock bar widget."""
        self.dock_bar = DockBar(self, self.config)
        self.setCentralWidget(self.dock_bar)
        
        # Ensure minimum size
        min_width = max(200, self.config.icon_size * 2)
        min_height = max(60, self.config.icon_size + 20)
        self.setMinimumSize(min_width, min_height)
        
        logger.info("Dock bar created")

    def showEvent(self, event):
        """Reposition dock after show to ensure correct placement."""
        super().showEvent(event)
        # Reposition on every show to handle screen geometry changes
        # (resolution change, monitor unplug, minimize/restore)
        # This is needed because X11BypassWindowManagerHint may not honor
        # setGeometry before show()
        
        # Use QTimer to ensure layout is finalized
        QTimer.singleShot(0, self.position_dock)
        logger.info("Scheduled post-show repositioning")

    def handle_screen_geometry_changed(self, geometry):
        """Handle screen geometry changes (resolution, monitor unplug, etc.).
        
        Args:
            geometry: New screen geometry
        """
        logger.info(f"Screen geometry changed to {geometry.width()}x{geometry.height()}")
        # Reposition dock to match new screen dimensions
        self.position_dock()
        
        # If auto-hide is enabled, recalculate hidden position
        if self.config.auto_hide and hasattr(self, 'hide_animation'):
            self.setup_auto_hide()

    def position_dock(self):
        """Position dock at screen edge based on config."""
        # Get primary screen
        screen = self.screen()
        if not screen:
            screen = (
                QScreen.primaryScreen() if hasattr(QScreen, "primaryScreen") else None
            )
        if not screen:
            logger.error("No screen found")
            return

        geometry = screen.geometry()
        logger.info(f"Screen geometry: {geometry.width()}x{geometry.height()} at ({geometry.x()}, {geometry.y()})")

        # Calculate dock size based on content
        # For bottom/top: width is content-based, height is icon area
        # For left/right: width is icon area, height is full screen
        icon_area = self.config.icon_size + (self.config.appearance.padding * 2) + 20
        
        # Get the dock bar's size hint for content-based sizing
        self.dock_bar.adjustSize()
        content_size = self.dock_bar.sizeHint()
        
        if self.config.position == "bottom":
            # Content-based width, centered horizontally
            dock_width = max(content_size.width(), 200)  # Minimum 200px
            dock_height = icon_area
            dock_x = geometry.x() + (geometry.width() - dock_width) // 2  # Center horizontally
            dock_y = geometry.y() + geometry.height() - dock_height
        elif self.config.position == "top":
            dock_width = max(content_size.width(), 200)
            dock_height = icon_area
            dock_x = geometry.x() + (geometry.width() - dock_width) // 2  # Center horizontally
            dock_y = geometry.y()
        elif self.config.position == "left":
            dock_width = icon_area
            dock_height = geometry.height()
            dock_x = geometry.x()
            dock_y = geometry.y()
        else:  # right
            dock_width = icon_area
            dock_height = geometry.height()
            dock_x = geometry.x() + geometry.width() - dock_width
            dock_y = geometry.y()

        # Ensure sane minimum dimensions
        dock_width = max(dock_width, 100)
        dock_height = max(dock_height, 60)

        self.setGeometry(dock_x, dock_y, dock_width, dock_height)
        logger.info(
            f"Dock positioned at {self.config.position}: x={dock_x}, y={dock_y}, w={dock_width}, h={dock_height}"
        )
        logger.info(f"Dock rect after setGeometry: {self.geometry()}")

    def handle_running_apps_changed(self, apps: dict[str, list[int]]):
        """Handle running apps changed signal.

        Args:
            apps: Dict mapping desktop_path to window IDs
        """
        # Store previous state to detect launches
        if not hasattr(self, "_previous_apps"):
            self._previous_apps = {}

        # Detect newly launched apps
        if self.config.bounce_on_launch:
            for desktop_path, window_ids in apps.items():
                if desktop_path not in self._previous_apps and window_ids:
                    # App just launched
                    # Find icon and trigger bounce
                    for icon in self.dock_bar.pinned_icons:
                        if icon.app_entry.desktop_path == desktop_path:
                            icon.start_bounce()
                            break

        self._previous_apps = apps.copy()

        # Forward to dock_bar
        self.dock_bar.update_running_apps(apps)

    def setup_auto_hide(self):
        """Setup auto-hide animations and event filter."""
        # Calculate hidden position (off-screen)
        if self.config.position == "bottom":
            hidden_offset = self.height() - 2  # Leave 2px visible
            self.hidden_pos = QPoint(self.x(), self.y() + hidden_offset)
        elif self.config.position == "left":
            hidden_offset = self.width() - 2
            self.hidden_pos = QPoint(self.x() - hidden_offset, self.y())
        else:  # right
            hidden_offset = self.width() - 2
            self.hidden_pos = QPoint(self.x() + hidden_offset, self.y())

        self.shown_pos = self.pos()

        # Create animations
        self.show_animation = QPropertyAnimation(self, b"pos")
        self.show_animation.setDuration(250)
        self.show_animation.setEasingCurve(QEasingCurve.Type.OutCubic)

        self.hide_animation = QPropertyAnimation(self, b"pos")
        self.hide_animation.setDuration(250)
        self.hide_animation.setEasingCurve(QEasingCurve.Type.InCubic)

        # Install event filter to track mouse
        QApplication.instance().installEventFilter(self)

        logger.info("Auto-hide setup complete")

    def eventFilter(self, obj, event):
        """Filter mouse events for auto-hide."""
        if not self.config.auto_hide:
            return super().eventFilter(obj, event)

        if event.type() == QEvent.Type.MouseMove:
            # Check if cursor near dock edge
            global_pos = (
                event.globalPosition().toPoint()
                if hasattr(event, "globalPosition")
                else event.globalPos()
            )

            # Convert to widget coordinates
            local_pos = self.mapFromGlobal(global_pos)

            # Check if mouse is over dock (with some margin)
            margin = 5
            in_dock_area = (
                self.rect()
                .adjusted(-margin, -margin, margin, margin)
                .contains(local_pos)
            )

            if in_dock_area and self.auto_hide_state == "hidden":
                self.show_dock()
            elif not in_dock_area and self.auto_hide_state == "visible":
                self.start_hide_timer()

        return super().eventFilter(obj, event)

    def show_dock(self):
        """Show dock with animation."""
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
        logger.debug("Showing dock")

    def start_hide_timer(self):
        """Start timer before hiding."""
        self.hide_timer.start(self.config.auto_hide_delay_ms)

    def start_hide(self):
        """Hide dock with animation."""
        if self.auto_hide_state == "hidden":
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
        logger.debug("Hiding dock")

    def closeEvent(self, event):
        """Clean up on close."""
        if hasattr(self, "task_manager"):
            self.task_manager.stop()
            self.task_manager.wait()  # Wait for thread to finish
        super().closeEvent(event)
