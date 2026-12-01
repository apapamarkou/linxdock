"""Folder icon with popup grid."""

import logging
import os
from pathlib import Path

from PyQt6.QtCore import QPoint, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen
from PyQt6.QtWidgets import (
    QFileIconProvider,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QScrollArea,
    QSizePolicy,
    QToolButton,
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
        self.setFixedSize(size + 16, size + 24)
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
            layout.setSpacing(16)
            layout.setContentsMargins(16, 16, 16, 16)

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


# ─────────────────────────────────────────────────────────────────────────── #
#  Home-directory folder (macOS-style "fan / grid / list" dock folder)        #
# ─────────────────────────────────────────────────────────────────────────── #

_MAX_FILES = 9          # maximum items shown in the popup
_ICON_PROVIDER = None   # lazy singleton so we don't pay the cost at import time


def _file_icon_provider() -> QFileIconProvider:
    global _ICON_PROVIDER
    if _ICON_PROVIDER is None:
        _ICON_PROVIDER = QFileIconProvider()
    return _ICON_PROVIDER


def _recent_files(folder_path: str, n: int = _MAX_FILES) -> list[Path]:
    """Return up to *n* regular files from *folder_path*, newest first."""
    try:
        p = Path(folder_path)
        if not p.is_dir():
            return []
        entries = []
        for child in p.iterdir():
            if child.name.startswith("."):
                continue          # skip hidden files
            if child.is_file():
                try:
                    entries.append((child.stat().st_mtime, child))
                except OSError:
                    pass
        entries.sort(reverse=True)        # newest first
        return [child for _, child in entries[:n]]
    except OSError:
        return []


def _open_path(path: str):
    """Open a file or directory with the default application."""
    from PyQt6.QtCore import QUrl
    from PyQt6.QtGui import QDesktopServices
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))


# ---- File tile for the popup ------------------------------------------------

class _FileTile(QWidget):
    """A single file item — painted as icon + truncated filename."""

    def __init__(self, file_path: Path, tile_size: int, on_open=None):
        super().__init__()
        self._path = file_path
        self._tile_size = tile_size
        self._on_open = on_open
        from PyQt6.QtCore import QFileInfo
        ico = _file_icon_provider().icon(QFileInfo(str(file_path)))
        self._pixmap = ico.pixmap(QSize(tile_size, tile_size))
        self.setFixedSize(tile_size + 12, tile_size + 26)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setToolTip(file_path.name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            _open_path(str(self._path))
            if self._on_open:
                self._on_open()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        s = self._tile_size
        x = (self.width() - s) // 2
        p.drawPixmap(x, 2, s, s, self._pixmap)
        # Filename label
        name = self._path.name
        if len(name) > 13:
            name = name[:12] + "…"
        p.setPen(Qt.GlobalColor.white)
        f = p.font()
        f.setPixelSize(11)
        p.setFont(f)
        p.drawText(0, s + 4, self.width(), 18,
                   Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, name)
        p.end()


# ---- File row for list / accordion view ------------------------------------

class _FileRow(QWidget):
    """A file shown as a horizontal row: small icon + name."""

    _ROW_H = 48

    def __init__(self, file_path: Path, icon_size: int = 24, on_open=None):
        super().__init__()
        self._path = file_path
        self._on_open = on_open
        from PyQt6.QtCore import QFileInfo
        ico = _file_icon_provider().icon(QFileInfo(str(file_path)))
        self._pixmap = ico.pixmap(QSize(icon_size, icon_size))
        self._icon_size = icon_size
        self.setFixedHeight(self._ROW_H)
        self.setMinimumWidth(360)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setToolTip(str(file_path))
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            _open_path(str(self._path))
            if self._on_open:
                self._on_open()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        s = self._icon_size
        y = (self._ROW_H - s) // 2
        p.drawPixmap(8, y, s, s, self._pixmap)
        name = self._path.name
        p.setPen(Qt.GlobalColor.white)
        f = p.font()
        f.setPixelSize(13)
        p.setFont(f)
        fm = p.fontMetrics()
        max_w = self.width() - s - 20
        if max_w > 0 and fm.horizontalAdvance(name) > max_w:
            while len(name) > 1 and fm.horizontalAdvance(name + "…") > max_w:
                name = name[:-1]
            name += "…"
        p.drawText(s + 14, 0, self.width() - s - 18, self._ROW_H,
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, name)
        p.end()

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)


# ---- Popup container --------------------------------------------------------

_POPUP_STYLE = """
QWidget#HomeFolderPopup {
    background-color: rgba(28, 28, 44, 245);
    border-radius: 12px;
    border: 1px solid rgba(255, 255, 255, 50);
}
QWidget#HFHeader {
    background: transparent;
}
QPushButton#HFOpenBtn {
    color: rgba(200,200,255,230);
    text-align: left;
    padding: 0px 6px;
    background: transparent;
    border: none;
    font-size: 11px;
}
QPushButton#HFOpenBtn:hover {
    color: white;
}
"""


class HomeFolderPopup(QWidget):
    """macOS-style folder popup: accordion, list, or grid of recent files."""

    # view_type: "grid" | "list" | "accordion"
    def __init__(self, parent_icon: "HomeDirFolderIcon", files: list[Path],
                 config: DockConfig, view_type: str = "grid"):
        super().__init__(None, Qt.WindowType.FramelessWindowHint)
        self._parent_icon = parent_icon
        self._files = files          # already sorted newest→oldest, oldest last
        self._config = config
        self._view_type = view_type
        self.setObjectName("HomeFolderPopup")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(_POPUP_STYLE)
        self._build()

    # -- building UI ----------------------------------------------------------

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(4)

        # Header: folder name + "open in file manager" arrow/button
        header = QWidget()
        header.setObjectName("HFHeader")
        hdr_layout = QHBoxLayout(header)
        hdr_layout.setContentsMargins(4, 0, 4, 0)
        hdr_layout.setSpacing(6)

        from PyQt6.QtWidgets import QPushButton
        open_btn = QPushButton()
        open_btn.setObjectName("HFOpenBtn")
        open_btn.setFlat(True)
        open_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        # Arrow + folder name
        folder_name = Path(self._parent_icon.folder_path).name or self._parent_icon.folder_path
        open_btn.setText(f"↑  {folder_name}")
        open_btn.setToolTip(f"Open {self._parent_icon.folder_path} in file manager")
        open_btn.clicked.connect(self._open_in_manager)
        hdr_layout.addWidget(open_btn, 1)

        outer.addWidget(header)

        # Thin separator
        sep = QWidget()
        sep.setFixedHeight(1)
        sep.setStyleSheet("background: rgba(255,255,255,40);")
        outer.addWidget(sep)

        if not self._files:
            lbl = QLabel("No files in this folder")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setStyleSheet("color: rgba(255,255,255,120); padding: 16px;")
            outer.addWidget(lbl)
        elif self._view_type == "grid":
            outer.addWidget(self._build_grid())
        elif self._view_type == "list":
            outer.addWidget(self._build_list())
        else:  # accordion (default fallback)
            outer.addWidget(self._build_accordion())

        self.adjustSize()

    def _close_self(self):
        self._parent_icon.close_popup()

    def _open_in_manager(self):
        _open_path(self._parent_icon.folder_path)
        self._close_self()

    def _build_grid(self) -> QWidget:
        """3-column grid of file tiles."""
        host = QWidget()
        host.setObjectName("HFGrid")
        host.setStyleSheet(
            "QWidget#HFGrid { background-color: rgba(30, 30, 46, 240);"
            " border-radius: 8px; }"
        )
        cols = 3
        tile_size = self._config.icon_size
        layout = QGridLayout(host)
        layout.setSpacing(16)
        layout.setContentsMargins(12, 12, 12, 12)
        # Files are newest→oldest; show oldest at bottom-left per macOS convention
        # (flip so bottom row = oldest = index 0 visually when reading grid top→bottom)
        # We draw top-to-bottom, so index 0 of reversed list is at top-left.
        display = list(reversed(self._files))   # oldest first → top-left; newest → bottom-right
        for idx, f in enumerate(display):
            row, col = divmod(idx, cols)
            tile = _FileTile(f, tile_size, on_open=self._close_self)
            layout.addWidget(tile, row, col)
        return host

    def _build_list(self) -> QWidget:
        """Vertical list of file rows — newest on top."""
        host = QWidget()
        host.setObjectName("HFList")
        host.setStyleSheet(
            "QWidget#HFList { background-color: rgba(30, 30, 46, 240);"
            " border-radius: 8px; }"
        )
        layout = QVBoxLayout(host)
        layout.setSpacing(2)
        layout.setContentsMargins(6, 6, 6, 6)
        for f in self._files:          # newest first
            row = _FileRow(f, icon_size=32, on_open=self._close_self)
            layout.addWidget(row)
        return host

    def _build_accordion(self) -> QWidget:
        """Fan / accordion stack: files stagger vertically, newest at bottom."""
        # In macOS the fan shows files in a curved arc from the dock icon.
        # We approximate it as a vertical stack with newest at the bottom,
        # each item slightly indented to give the fan feel.
        host = QWidget()
        host.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        layout = QVBoxLayout(host)
        layout.setSpacing(2)
        layout.setContentsMargins(4, 4, 4, 4)
        # Oldest at top, newest at bottom (reverse)
        for idx, f in enumerate(reversed(self._files)):
            row = _FileRow(f, icon_size=32, on_open=self._close_self)
            layout.addWidget(row)
        return host

    # -- event handling -------------------------------------------------------

    def focusOutEvent(self, event):
        self.close()
        super().focusOutEvent(event)


# ---- The dock icon widget ---------------------------------------------------

class HomeDirFolderIcon(QWidget):
    """Dock icon representing a filesystem directory (macOS-style).

    Left-click opens the recent-files popup in the configured view mode.
    Right-click shows a context menu to change view, open in file manager,
    or remove the folder from the dock.
    """

    def __init__(self, folder_path: str, config: DockConfig, view_type: str = "grid"):
        super().__init__()
        self.folder_path = folder_path
        self.config = config
        self.view_type = view_type    # "grid" | "list" | "accordion"
        self.popup = None
        self.setObjectName("HomeDirFolderIcon")
        self._setup_ui()
        # Refresh files every 10 s when the popup is not open
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(10_000)
        self._refresh_timer.timeout.connect(self._prefetch_files)
        self._refresh_timer.start()
        self._files: list[Path] = []
        self._prefetch_files()

    def _setup_ui(self):
        # Try to get a themed icon for the specific folder (e.g. Downloads, Documents)
        name = Path(self.folder_path).name.lower()
        icon_map = {
            "downloads": "folder-download",
            "documents": "folder-documents",
            "music":     "folder-music",
            "pictures":  "folder-pictures",
            "videos":    "folder-videos",
            "desktop":   "user-desktop",
            "templates": "folder-templates",
            "public":    "folder-publicshare",
        }
        icon_name = icon_map.get(name, "folder")
        icon = QIcon.fromTheme(icon_name)
        if icon.isNull():
            icon = QIcon.fromTheme("folder")
        self._pixmap = icon.pixmap(QSize(self.config.icon_size, self.config.icon_size))
        self.setToolTip(Path(self.folder_path).name or self.folder_path)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFixedSize(self.config.icon_size, self.config.icon_size)
        logger.debug(f"HomeDirFolderIcon created for {self.folder_path}")

    def _prefetch_files(self):
        self._files = _recent_files(self.folder_path)

    # -- dock bar helpers -----------------------------------------------------

    def _dock_bar(self):
        w = self
        while w is not None:
            if hasattr(w, "_icon_slots"):
                return w
            w = w.parent()
        return None

    def _remove_self(self):
        db = self._dock_bar()
        if db is not None:
            db.remove_home_folder(self.folder_path)

    def _set_view(self, vtype: str):
        self.view_type = vtype
        db = self._dock_bar()
        if db is not None:
            db.config.home_folder_views[self.folder_path] = vtype
            from .config import save_config
            save_config(db.config)
        # Re-open popup with new view if it was open
        if self.popup and self.popup.isVisible():
            self.close_popup()
            self.show_popup()

    # -- popup management -----------------------------------------------------

    def toggle_popup(self):
        if self.popup and self.popup.isVisible():
            self.close_popup()
        else:
            self.show_popup()

    def show_popup(self):
        self._prefetch_files()
        content = HomeFolderPopup(self, self._files, self.config, self.view_type)

        from .layer_shell import layer_shell_active
        if layer_shell_active():
            from .overlay_popup import OverlayPopup
            dock_window = self.window()
            anchor = dock_window.local_to_screen(
                self.mapTo(dock_window, self.rect().center())
            )
            screen = self.screen()
            self.popup = OverlayPopup(
                content, anchor, screen, placement="above", dock_window=dock_window
            )
            self.popup.closed.connect(lambda: setattr(self, "popup", None))
            logger.info(f"overlay popup: home folder '{self.folder_path}' ({self.view_type})")
        else:
            self.popup = content
            icon_global = self.mapToGlobal(QPoint(0, 0))
            content.adjustSize()
            px = icon_global.x() + self.width() // 2 - content.width() // 2
            py = icon_global.y() - content.height() - 10
            if self.screen():
                sg = self.screen().geometry()
                if py < sg.top():
                    py = icon_global.y() + self.height() + 10
            content.move(px, py)
            content.show()
            logger.info(f"native popup: home folder '{self.folder_path}' ({self.view_type})")

    def close_popup(self):
        if self.popup:
            self.popup.close()
            self.popup = None

    # -- events ---------------------------------------------------------------

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_popup()
        elif event.button() == Qt.MouseButton.RightButton:
            self._show_context_menu(event.globalPosition().toPoint())
        else:
            super().mouseReleaseEvent(event)

    def _show_context_menu(self, global_pos):
        from .layer_shell import layer_shell_active

        # Build view-type sub-items
        def _set_grid():      self._set_view("grid")
        def _set_list():      self._set_view("list")
        def _set_accordion(): self._set_view("accordion")

        def _open_mgr():
            _open_path(self.folder_path)

        view_label = {
            "grid": "View: Grid  ✓ / List / Accordion",
            "list": "View: Grid / List  ✓ / Accordion",
            "accordion": "View: Grid / List / Accordion  ✓",
        }.get(self.view_type, "View: Grid / List / Accordion")

        from .context_menu import _SEP

        items = [
            (f'Open "{Path(self.folder_path).name}"', _open_mgr, True),
            _SEP,
            ("View: Grid",       _set_grid,      self.view_type != "grid"),
            ("View: List",       _set_list,       self.view_type != "list"),
            ("View: Accordion",  _set_accordion,  self.view_type != "accordion"),
            _SEP,
            ("Remove from Dock", self._remove_self, True),
        ]

        if layer_shell_active():
            from .context_menu import _show_overlay_menu
            dock_window = self.window()
            anchor = dock_window.local_to_screen(
                self.mapTo(dock_window, self.rect().center())
            )
            _show_overlay_menu(items, anchor, self, dock_window=dock_window)
        else:
            from PyQt6.QtWidgets import QMenu
            menu = QMenu(self)
            for item in items:
                if item is _SEP:
                    menu.addSeparator()
                else:
                    label, cb, enabled = item
                    act = menu.addAction(label)
                    act.setEnabled(enabled)
                    act.triggered.connect(cb)
            menu.exec(global_pos)

    # -- painting (DockBar paints us; this is a no-op hit-test widget) --------

    def paintEvent(self, event):
        pass
