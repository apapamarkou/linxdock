"""Folder icon with popup grid."""

import logging

from PyQt6.QtCore import QPoint, QSize, Qt
from PyQt6.QtGui import QIcon, QPainter
from PyQt6.QtWidgets import (
    QGridLayout,
    QLabel,
    QMenu,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .config import DockConfig
from .desktop_entry import parse_desktop_file
from .icon_theme import get_icon

logger = logging.getLogger(__name__)


class AppTile(QWidget):
    """A visible, clickable app tile used inside folder popups."""

    def __init__(self, app, config: DockConfig, on_launch=None):
        super().__init__()
        self.app_entry = app
        self.config = config
        self._on_launch = on_launch
        size = config.icon_size
        icon = get_icon(app.icon_name, size)
        self._pixmap = icon.pixmap(QSize(size, size))
        self.setToolTip(app.name)
        self.setFixedSize(size + 8, size + 20)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            from .context_menu import launch_action_cmd
            if self.app_entry.exec_cmd:
                launch_action_cmd(self.app_entry.exec_cmd)
                logger.info(f"Launched {self.app_entry.name} from folder")
            if self._on_launch:
                self._on_launch()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        size = self.config.icon_size
        x = (self.width() - size) // 2
        painter.drawPixmap(x, 0, size, size, self._pixmap)
        painter.setPen(Qt.GlobalColor.white)
        f = painter.font()
        f.setPixelSize(10)
        painter.setFont(f)
        name = self.app_entry.name
        if len(name) > 10:
            name = name[:9] + "…"
        painter.drawText(
            0, size + 2, self.width(), 16,
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, name,
        )


class FolderIcon(QWidget):
    """Folder icon that opens popup grid of apps."""

    def __init__(self, name: str, children: list[str], config: DockConfig):
        super().__init__()
        self.name = name
        self.children = children
        self.config = config
        self.popup = None
        self.setObjectName("FolderIcon")
        self.setup_ui()

    def setup_ui(self):
        """Load pixmap; transparent hit-test widget."""
        icon = QIcon.fromTheme("folder")
        self._pixmap = icon.pixmap(QSize(self.config.icon_size, self.config.icon_size))
        self.setToolTip(self.name)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFixedSize(self.config.icon_size, self.config.icon_size)
        logger.debug(f"FolderIcon created for {self.name}")

    def _dock_bar(self):
        w = self
        while w is not None:
            if hasattr(w, "_icon_slots"):
                return w
            w = w.parent()
        return None

    def _add_app_to_folder(self):
        from .app_chooser import choose_application
        dock_bar = self._dock_bar()
        if dock_bar is None:
            return
        exclude = set()
        for children in dock_bar.config.pinned_folders.values():
            exclude.update(children)

        from .layer_shell import layer_shell_active
        if layer_shell_active():
            # In-process dialogs open fullscreen under layer-shell; use a
            # clean child process instead.
            import json
            from .dialog_runner import spawn_dialog

            def _add_result(path):
                if not path:
                    return
                dock_bar.add_app_to_folder(self.name, path)
                self.children = dock_bar.config.pinned_folders[self.name]
                logger.info(f"Added {path} to folder '{self.name}'")

            spawn_dialog("appchooser", [json.dumps(sorted(exclude))],
                        on_result=_add_result)
            return

        path = choose_application(self.window(), exclude)
        if path:
            dock_bar.add_app_to_folder(self.name, path)
            self.children = dock_bar.config.pinned_folders[self.name]
            logger.info(f"Added {path} to folder '{self.name}'")

    def _remove_folder(self):
        dock_bar = self._dock_bar()
        if dock_bar is None:
            return
        dock_bar.remove_folder(self.name)
        logger.info(f"Removed folder '{self.name}'")

    def mouseReleaseEvent(self, event):
        """Handle clicks."""
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_popup()
        elif event.button() == Qt.MouseButton.RightButton:
            from .layer_shell import layer_shell_active
            if layer_shell_active():
                from .context_menu import _show_overlay_menu
                items = [
                    ("Open Folder", self.show_popup, True),
                    ("Add App to Folder...", self._add_app_to_folder, True),
                    ("Remove Folder", self._remove_folder, True),
                ]
                dock_window = self.window()
                anchor = dock_window.local_to_screen(self.mapTo(dock_window, self.rect().center()))
                _show_overlay_menu(items, anchor, self, dock_window=dock_window)
                logger.info("overlay popup: folder context menu")
            else:
                logger.info("native popup: folder context menu")
                menu = QMenu(self)
                menu.addAction(QIcon.fromTheme("folder-open"), "Open Folder", self.show_popup)
                menu.addAction(
                    QIcon.fromTheme("list-add"),
                    "Add App to Folder...",
                    self._add_app_to_folder,
                )
                menu.addAction(
                    QIcon.fromTheme("list-remove"),
                    "Remove Folder",
                    self._remove_folder,
                )
                menu.exec(event.globalPosition().toPoint())
        else:
            super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        """No-op: DockBar paints us."""

    def toggle_popup(self):
        """Toggle folder popup visibility."""
        if self.popup and self.popup.isVisible():
            self.popup.close()
            self.popup = None
        else:
            self.show_popup()

    def show_popup(self):
        """Show folder popup with app grid (or the empty-folder placeholder)."""
        apps = []
        for desktop_path in self.children:
            app_entry = parse_desktop_file(desktop_path)
            if app_entry:
                apps.append(app_entry)

        content = FolderPopup(self, apps, self.config)

        from .layer_shell import layer_shell_active
        if layer_shell_active():
            from .overlay_popup import OverlayPopup
            dock_window = self.window()
            anchor = dock_window.local_to_screen(self.mapTo(dock_window, self.rect().center()))
            screen = self.screen()
            self.popup = OverlayPopup(content, anchor, screen, placement="above",
                                      dock_window=dock_window)
            self.popup.closed.connect(lambda: setattr(self, "popup", None))
            logger.info(f"overlay popup: folder '{self.name}' with {len(apps)} apps")
        else:
            self.popup = content
            icon_global_pos = self.mapToGlobal(QPoint(0, 0))
            popup_x = icon_global_pos.x()
            popup_y = icon_global_pos.y() - content.height() - 10
            screen_geo = self.screen().geometry()
            if popup_y < screen_geo.top():
                popup_y = icon_global_pos.y() + self.height() + 10
            content.move(popup_x, popup_y)
            content.show()
            logger.info(f"native popup: folder '{self.name}' with {len(apps)} apps")

    def close_popup(self):
        """Close folder popup."""
        if self.popup:
            self.popup.close()
            self.popup = None


class FolderPopup(QWidget):
    """Popup window showing folder contents in grid (max 20 visible, then scrolls)."""

    def __init__(self, parent, apps: list, config: DockConfig):
        super().__init__(None, Qt.WindowType.FramelessWindowHint)
        self.parent_folder = parent
        self.apps = apps
        self.config = config
        self.setObjectName("FolderPopup")
        self.setup_ui()

    def setup_ui(self):
        """Create popup grid UI."""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        if not self.apps:
            # Empty folder placeholder
            label = QLabel("Drag apps here\n(use right-click → Add App to Folder...)")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet("color: rgba(255, 255, 255, 150); padding: 24px;")
            outer.addWidget(label)
        else:
            grid_host = QWidget()
            layout = QGridLayout(grid_host)
            layout.setSpacing(8)
            layout.setContentsMargins(12, 12, 12, 12)

            for i, app in enumerate(self.apps):
                tile = AppTile(app, self.config, on_launch=self.close_after_launch)
                row = i // 4
                col = i % 4
                layout.addWidget(tile, row, col)

            if len(self.apps) > 20:
                # Scrollable popup for large folders
                scroll = QScrollArea()
                scroll.setWidgetResizable(True)
                scroll.setWidget(grid_host)
                scroll.setFrameShape(QScrollArea.Shape.NoFrame)
                scroll.setFixedSize(4 * (self.config.icon_size + 28) + 24,
                                    5 * (self.config.icon_size + 40))
                outer.addWidget(scroll)
            else:
                outer.addWidget(grid_host)

        # Style
        self.setStyleSheet("""
            QWidget#FolderPopup {
                background-color: rgba(30, 30, 46, 240);
                border-radius: 12px;
                border: 1px solid rgba(255, 255, 255, 50);
            }
        """)

        self.adjustSize()

    def close_after_launch(self):
        """Close popup after app is launched."""
        self.parent_folder.close_popup()

    def focusOutEvent(self, event):
        """Close when focus lost."""
        self.close()
        super().focusOutEvent(event)
