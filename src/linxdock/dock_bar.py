"""Dock bar widget with app icons."""

import logging

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QBrush, QColor, QPainter, QPen
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QWidget

from .animations import compute_zoom_scale
from .app_icon import AppIcon
from .config import DockConfig
from .context_menu import create_dock_context_menu
from .desktop_entry import parse_desktop_file
from .folder_icon import FolderIcon
from .trash_icon import TrashIcon

logger = logging.getLogger(__name__)


class SeparatorWidget(QFrame):
    """Thin vertical line separator."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Separator")
        self.setFrameShape(QFrame.Shape.VLine)
        self.setFrameShadow(QFrame.Shadow.Sunken)
        self.setStyleSheet("background-color: rgba(255, 255, 255, 50); max-width: 1px;")
        self.setFixedWidth(1)


class DockBar(QWidget):
    """Central dock bar widget."""

    def __init__(self, parent, config: DockConfig):
        super().__init__(parent)
        self.config = config
        self.setObjectName("DockBar")
        self.pinned_icons = []
        self.running_icons = []

        # Drag-drop state
        self.insertion_index = None
        self.setAcceptDrops(True)

        self.setup_layout()
        self.load_pinned_apps()

    def setup_layout(self):
        """Create layout."""
        # Horizontal layout for bottom dock
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(
            self.config.appearance.padding,
            self.config.appearance.padding,
            self.config.appearance.padding,
            self.config.appearance.padding,
        )
        self.layout.setSpacing(self.config.appearance.icon_spacing)
        self.layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        logger.info("Dock bar layout created")

    def load_pinned_apps(self):
        """Load pinned apps from config and create icons."""
        for desktop_path in self.config.pinned_apps:
            app_entry = parse_desktop_file(desktop_path)
            if app_entry:
                app_entry.is_pinned = True
                icon = AppIcon(app_entry, self.config)
                self.layout.addWidget(icon)
                self.pinned_icons.append(icon)
                logger.info(f"Added pinned app: {app_entry.name}")
            else:
                logger.warning(f"Failed to load pinned app: {desktop_path}")

        # Add folders
        for folder_name, children in self.config.pinned_folders.items():
            folder_icon = FolderIcon(folder_name, children, self.config)
            self.layout.addWidget(folder_icon)
            logger.info(f"Added folder: {folder_name} with {len(children)} apps")

        # Add separator between pinned and running
        if self.pinned_icons:
            self.separator = SeparatorWidget()
            self.layout.addWidget(self.separator)

        # Add stretch spacer before trash
        self.layout.addStretch(1)

        # Add trash icon (always at end)
        self.trash_icon = TrashIcon(self.config)
        self.layout.addWidget(self.trash_icon)

        if not self.pinned_icons:
            logger.warning("No pinned apps loaded")

    def mouseReleaseEvent(self, event):
        """Handle right-click on empty dock area."""
        if event.button() == Qt.MouseButton.RightButton:
            menu = create_dock_context_menu(self, self)
            menu.exec(event.globalPosition().toPoint())
        else:
            super().mouseReleaseEvent(event)

    def handle_icon_hover(self, hovered_icon):
        """Update zoom for all icons based on cursor position.

        Args:
            hovered_icon: The icon widget being hovered
        """
        if not self.config.zoom_enabled:
            return

        # Get cursor position in dock bar coordinates
        cursor_pos = self.mapFromGlobal(
            hovered_icon.mapToGlobal(hovered_icon.rect().center())
        )
        cursor_x = cursor_pos.x()

        # Update zoom for all pinned icons
        for icon in self.pinned_icons:
            icon_rect = icon.geometry()
            icon_center_x = icon_rect.center().x()

            scale = compute_zoom_scale(
                cursor_x,
                icon_center_x,
                self.config.zoom_factor,
                self.config.zoom_range,
                self.config.appearance.icon_spacing,
                self.config.icon_size,
            )

            icon.set_zoom_scale(scale)

    def handle_icon_leave(self, icon_widget):
        """Reset all icon zooms when mouse leaves.

        Args:
            icon_widget: The icon widget mouse left from
        """
        # Reset all icons to normal size
        for icon in self.pinned_icons:
            icon.set_zoom_scale(1.0)

    def mouseMoveEvent(self, event):
        """Handle mouse move for zoom effect."""
        if self.config.zoom_enabled and self.pinned_icons:
            cursor_x = event.pos().x()

            for icon in self.pinned_icons:
                icon_rect = icon.geometry()
                icon_center_x = icon_rect.center().x()

                scale = compute_zoom_scale(
                    cursor_x,
                    icon_center_x,
                    self.config.zoom_factor,
                    self.config.zoom_range,
                    self.config.appearance.icon_spacing,
                    self.config.icon_size,
                )

                icon.set_zoom_scale(scale)

        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        """Reset zoom when mouse leaves dock."""
        for icon in self.pinned_icons:
            icon.set_zoom_scale(1.0)
        super().leaveEvent(event)

    def dragEnterEvent(self, event):
        """Accept drag enter if valid MIME type."""
        mime = event.mimeData()
        if mime.hasFormat("application/x-linxdock-reorder") or mime.hasFormat(
            "application/x-linxpad-desktop-path"
        ):
            event.acceptProposedAction()
            logger.debug("Drag enter accepted")
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        """Update insertion indicator during drag."""
        if not (
            event.mimeData().hasFormat("application/x-linxdock-reorder")
            or event.mimeData().hasFormat("application/x-linxpad-desktop-path")
        ):
            event.ignore()
            return

        # Calculate insertion index based on cursor position
        pos = event.position().toPoint()
        self.insertion_index = self.get_drop_index(pos.x())
        self.update()  # Trigger paintEvent to draw indicator

        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        """Clear insertion indicator when drag leaves."""
        self.insertion_index = None
        self.update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        """Handle drop to reorder or pin app."""
        mime = event.mimeData()

        if mime.hasFormat("application/x-linxdock-reorder"):
            # Reorder existing pinned app
            desktop_path = bytes(mime.data("application/x-linxdock-reorder")).decode(
                "utf-8"
            )
            self.reorder_pinned_app(desktop_path, self.insertion_index)
            event.acceptProposedAction()

        elif mime.hasFormat("application/x-linxpad-desktop-path"):
            # Pin new app from linxpad
            desktop_path = bytes(
                mime.data("application/x-linxpad-desktop-path")
            ).decode("utf-8")
            self.pin_app(desktop_path, self.insertion_index)
            event.acceptProposedAction()

        else:
            event.ignore()

        self.insertion_index = None
        self.update()

    def get_drop_index(self, x: int) -> int:
        """Calculate drop index from x position.

        Args:
            x: X coordinate in dock bar

        Returns:
            Index where item should be inserted (0 to len(pinned_icons))
        """
        if not self.pinned_icons:
            return 0

        for i, icon in enumerate(self.pinned_icons):
            icon_rect = icon.geometry()
            if x < icon_rect.center().x():
                return i

        return len(self.pinned_icons)

    def reorder_pinned_app(self, desktop_path: str, new_index: int):
        """Reorder pinned app to new index.

        Args:
            desktop_path: .desktop file path
            new_index: Target index (None = append)
        """
        try:
            old_index = self.config.pinned_apps.index(desktop_path)
        except ValueError:
            logger.warning(f"App not in pinned list: {desktop_path}")
            return

        if new_index is None:
            new_index = len(self.config.pinned_apps)

        # Clamp index
        new_index = max(0, min(new_index, len(self.config.pinned_apps)))

        if old_index == new_index:
            return  # No change

        # Reorder in config
        self.config.pinned_apps.insert(
            new_index, self.config.pinned_apps.pop(old_index)
        )

        # Save config
        from .config import save_config

        save_config(self.config)

        # Rebuild icon layout
        self.rebuild_pinned_icons()

        logger.info(f"Reordered {desktop_path} from index {old_index} to {new_index}")

    def pin_app(self, desktop_path: str, index: int | None = None):
        """Pin app to dock.

        Args:
            desktop_path: .desktop file path
            index: Insertion index (None = append)
        """
        if desktop_path in self.config.pinned_apps:
            logger.info(f"App already pinned: {desktop_path}")
            return

        # Parse desktop file
        app_entry = parse_desktop_file(desktop_path)
        if not app_entry:
            logger.error(f"Failed to parse desktop file: {desktop_path}")
            return

        # Add to config
        if index is None:
            self.config.pinned_apps.append(desktop_path)
        else:
            self.config.pinned_apps.insert(index, desktop_path)

        # Save config
        from .config import save_config

        save_config(self.config)

        # Rebuild icon layout
        self.rebuild_pinned_icons()

        logger.info(f"Pinned app: {app_entry.name}")

    def unpin_app(self, desktop_path: str):
        """Unpin app from dock.

        Args:
            desktop_path: .desktop file path
        """
        if desktop_path not in self.config.pinned_apps:
            logger.warning(f"App not pinned: {desktop_path}")
            return

        self.config.pinned_apps.remove(desktop_path)

        # Save config
        from .config import save_config

        save_config(self.config)

        # Rebuild icon layout
        self.rebuild_pinned_icons()

        logger.info(f"Unpinned app: {desktop_path}")

    def rebuild_pinned_icons(self):
        """Rebuild pinned icon layout after reorder/pin/unpin."""
        # Remove all pinned icons from layout
        for icon in self.pinned_icons:
            self.layout.removeWidget(icon)
            icon.deleteLater()

        self.pinned_icons.clear()

        # Remove folders (they're not in pinned_icons, need to find them)
        for i in reversed(range(self.layout.count())):
            widget = self.layout.itemAt(i).widget()
            if widget and (isinstance(widget, (FolderIcon, TrashIcon))):
                self.layout.removeWidget(widget)
                widget.deleteLater()

        # Remove separator if it exists
        if hasattr(self, "separator"):
            self.layout.removeWidget(self.separator)
            self.separator.deleteLater()
            delattr(self, "separator")

        # Reload pinned apps (which also adds folders and trash)
        self.load_pinned_apps()

    def update_running_apps(self, apps: dict[str, list[int]]):
        """Update running indicators and running section.

        Args:
            apps: dict mapping desktop_path -> list of window IDs
        """
        # Update pinned icons
        for icon in self.pinned_icons:
            desktop_path = icon.app_entry.desktop_path
            if desktop_path in apps:
                icon.app_entry.is_running = True
                icon.app_entry.window_ids = apps[desktop_path]
            else:
                icon.app_entry.is_running = False
                icon.app_entry.window_ids = []
            icon.update()

        # Find unpinned running apps
        pinned_paths = {icon.app_entry.desktop_path for icon in self.pinned_icons}
        unpinned_running = {
            path: wids for path, wids in apps.items() if path not in pinned_paths
        }

        # Remove icons for apps that stopped running
        current_running_paths = {
            icon.app_entry.desktop_path for icon in self.running_icons
        }
        for path in list(current_running_paths):
            if path not in unpinned_running:
                # App stopped, remove icon
                for icon in list(self.running_icons):
                    if icon.app_entry.desktop_path == path:
                        self.layout.removeWidget(icon)
                        icon.deleteLater()
                        self.running_icons.remove(icon)
                        logger.info(f"Removed running icon: {path}")

        # Add icons for new running apps
        for path, window_ids in unpinned_running.items():
            # Check if already in running section
            if any(icon.app_entry.desktop_path == path for icon in self.running_icons):
                continue

            # Parse desktop file and create icon
            app_entry = parse_desktop_file(path)
            if app_entry:
                app_entry.is_running = True
                app_entry.window_ids = window_ids
                icon = AppIcon(app_entry, self.config)
                self.layout.addWidget(icon)
                self.running_icons.append(icon)
                logger.info(f"Added running icon: {app_entry.name}")

    def handle_set_badge(self, desktop_path: str, count: int):
        """Handle D-Bus SetBadge signal.

        Args:
            desktop_path: .desktop file path
            count: Badge count (0 to hide)
        """
        logger.info(f"Handling SetBadge for {desktop_path}: {count}")
        for icon in self.pinned_icons + self.running_icons:
            if icon.app_entry.desktop_path == desktop_path:
                icon.set_badge_count(count)
                break

    def handle_set_progress(self, desktop_path: str, progress: float):
        """Handle D-Bus SetProgress signal.

        Args:
            desktop_path: .desktop file path
            progress: Progress value 0.0-1.0 (-1.0 to hide)
        """
        logger.info(f"Handling SetProgress for {desktop_path}: {progress}")
        for icon in self.pinned_icons + self.running_icons:
            if icon.app_entry.desktop_path == desktop_path:
                icon.set_progress(progress)
                break

    def handle_bounce_app(self, desktop_path: str):
        """Handle D-Bus BounceApp signal.

        Args:
            desktop_path: .desktop file path
        """
        logger.info(f"Handling BounceApp for {desktop_path}")
        for icon in self.pinned_icons + self.running_icons:
            if icon.app_entry.desktop_path == desktop_path:
                icon.start_bounce()
                break

    def paintEvent(self, event):
        """Custom paint: rounded rectangle background + insertion indicator."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Background color with transparency
        bg_color = QColor(self.config.appearance.background_color)
        bg_color.setAlpha(int(self.config.transparency * 255))

        # Border color
        border_color = QColor(255, 255, 255, 30)

        # Draw rounded rectangle
        painter.setPen(QPen(border_color, 1))
        painter.setBrush(QBrush(bg_color))
        painter.drawRoundedRect(
            self.rect(),
            self.config.appearance.border_radius,
            self.config.appearance.border_radius,
        )

        # Draw insertion indicator
        if self.insertion_index is not None and self.pinned_icons:
            painter.setPen(QPen(QColor(255, 255, 255, 180), 2))

            if self.insertion_index == 0:
                # Before first icon
                if self.pinned_icons:
                    x = self.pinned_icons[0].geometry().left() - 2
                else:
                    x = self.config.appearance.padding
            elif self.insertion_index >= len(self.pinned_icons):
                # After last icon
                if self.pinned_icons:
                    x = self.pinned_icons[-1].geometry().right() + 2
                else:
                    x = self.width() - self.config.appearance.padding
            else:
                # Between icons
                prev_icon = self.pinned_icons[self.insertion_index - 1]
                next_icon = self.pinned_icons[self.insertion_index]
                x = (prev_icon.geometry().right() + next_icon.geometry().left()) // 2

            # Draw vertical line
            painter.drawLine(x, 10, x, self.height() - 10)
