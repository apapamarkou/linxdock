"""Folder icon widgets (app-folder and home-directory folder)."""

import logging
from pathlib import Path
from typing import ClassVar

from PyQt6.QtCore import QByteArray, QMimeData, QPoint, QSize, Qt, QTimer
from PyQt6.QtGui import QDrag, QIcon
from PyQt6.QtWidgets import QMenu, QWidget

from .config import DockConfig
from .desktop_entry import parse_desktop_file
from . import file_ops as file_ops  # noqa: PLC0414 – re-exported for testing
from .folder_popup import (
    FolderPopup,
    HomeFolderPopup,
    _animate_popup_hide,
    _animate_popup_show,
    make_open_folder_pixmap,
)
from .folder_scanner import _open_path
from .folder_scanner_thread import FolderScannerThread

logger = logging.getLogger(__name__)


def _find_dock_bar(widget):
    """Walk up the widget hierarchy to find the DockBar (has _icon_slots)."""
    w = widget
    while w is not None:
        if hasattr(w, "_icon_slots"):
            return w
        w = w.parent()
    return None


def _safe_close(widget):
    try:
        widget.close()
    except RuntimeError:
        pass


_LIVE_SCANNERS: set = set()


class FolderIcon(QWidget):
    """Folder icon that opens popup grid of apps."""

    def __init__(self, name: str, children: list[str], config: DockConfig):
        super().__init__()
        self.name = name
        self.children = children
        self.config = config
        self.popup = None
        self.setObjectName("FolderIcon")
        self._setup_ui()

    def _setup_ui(self):
        icon = QIcon.fromTheme("folder")
        self._pixmap = icon.pixmap(QSize(self.config.icon_size, self.config.icon_size))
        self.setToolTip(self.name)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFixedSize(self.config.icon_size, self.config.icon_size)
        self.setAcceptDrops(True)
        self.drag_hover = False

    def _dock_bar(self):
        return _find_dock_bar(self)

    def _add_app_to_folder(self):
        from .app_chooser import choose_application
        from .layer_shell import layer_shell_active

        dock_bar = self._dock_bar()
        if dock_bar is None:
            return
        exclude = {
            p for paths in dock_bar.config.pinned_folders.values() for p in paths
        }

        def _apply(path):
            if not path:
                return
            dock_bar.add_app_to_folder(self.name, path)
            self.children = dock_bar.config.pinned_folders[self.name]
            logger.info(f"Added {path} to folder '{self.name}'")

        if layer_shell_active():
            import json

            from .dialog_runner import spawn_dialog

            spawn_dialog("appchooser", [json.dumps(sorted(exclude))], on_result=_apply)
        else:
            _apply(choose_application(self.window(), exclude))

    def _remove_folder(self):
        dock_bar = self._dock_bar()
        if dock_bar is not None:
            dock_bar.remove_folder(self.name)
            logger.info(f"Removed folder '{self.name}'")

    def _accept_drop_mime(self, mime) -> bool:
        return (
            mime.hasFormat("application/x-linxdock-reorder")
            or mime.hasFormat("application/x-linxdock-pin")
            or mime.hasFormat("application/x-linxpad-desktop-path")
        )

    def move_files_into_folder(self, paths: list[Path]):
        """Move *paths* into this folder, with optional confirmation (Req 10.1–10.6).

        - Skips non-existent paths.
        - If ``config.confirm_folder_drop`` is True, shows a Move_Confirmation.
        - On confirm (or if confirmation is off), calls ``file_ops.move_into``.
        - Collects failures/conflicts and shows a summary dialog.
        """

        # Resolve the filesystem path for this named folder (not applicable for
        # HomeDirFolderIcon, which has its own override).
        # For app-folder (FolderIcon), no filesystem path exists — ignore
        # file drops silently (this method is only called by HomeDirFolderIcon).
        # This base implementation is a no-op guard; HomeDirFolderIcon overrides.
        logger.debug(
            "FolderIcon.move_files_into_folder called on app folder '%s'; "
            "file moves are only supported for home-directory folders",
            self.name,
        )

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start_pos = event.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        if not hasattr(self, "_drag_start_pos"):
            return
        from PyQt6.QtWidgets import QApplication

        if (
            event.pos() - self._drag_start_pos
        ).manhattanLength() < QApplication.startDragDistance():
            return
        mime = QMimeData()
        mime.setData(
            "application/x-linxdock-folder",
            QByteArray(f"named:{self.name}".encode("utf-8")),
        )
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(self._pixmap)
        drag.setHotSpot(self._pixmap.rect().center())
        drag.exec(Qt.DropAction.MoveAction)

    def dragEnterEvent(self, event):
        # Let folder-reorder drags bubble up to DockBar
        if event.mimeData().hasFormat("application/x-linxdock-folder"):
            event.ignore()
            return
        if self._accept_drop_mime(event.mimeData()) or event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.drag_hover = True
            if self.parent():
                self.parent().update()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat("application/x-linxdock-folder"):
            event.ignore()
            return
        if self._accept_drop_mime(event.mimeData()) or event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self.drag_hover = False
        if self.parent():
            self.parent().update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        mime = event.mimeData()
        if mime.hasFormat("application/x-linxdock-folder"):
            event.ignore()
            return
        desktop_path = None
        for fmt in (
            "application/x-linxdock-reorder",
            "application/x-linxdock-pin",
            "application/x-linxpad-desktop-path",
        ):
            if mime.hasFormat(fmt):
                desktop_path = bytes(mime.data(fmt)).decode("utf-8")
                break

        self.drag_hover = False
        if self.parent():
            self.parent().update()

        if desktop_path:
            dock_bar = self._dock_bar()
            if dock_bar is not None and desktop_path not in self.children:
                dock_bar.add_app_to_folder(self.name, desktop_path)
                self.children = dock_bar.config.pinned_folders[self.name]
                logger.info("Dropped '%s' into folder '%s'", desktop_path, self.name)
            event.acceptProposedAction()
        elif mime.hasUrls():
            # App-folders (FolderIcon) represent collections of .desktop shortcuts,
            # not filesystem directories — file drops are not meaningful here.
            # Req 10.6: silently ignore.
            logger.debug(
                "FolderIcon '%s': external file drop ignored (not a filesystem folder)",
                self.name,
            )
            event.ignore()
        else:
            event.ignore()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_popup()
        elif event.button() == Qt.MouseButton.RightButton:
            from .layer_shell import layer_shell_active

            items = [
                ("Open Folder", self.show_popup, True),
                ("Add App to Folder...", self._add_app_to_folder, True),
                ("Remove Folder", self._remove_folder, True),
            ]
            if layer_shell_active():
                from .context_menu import _show_overlay_menu

                dock_window = self.window()
                anchor = dock_window.local_to_screen(
                    self.mapTo(dock_window, self.rect().center())
                )
                _show_overlay_menu(items, anchor, self, dock_window=dock_window)
            else:
                menu = QMenu(self)
                menu.addAction(
                    QIcon.fromTheme("folder-open"), "Open Folder", self.show_popup
                )
                menu.addAction(
                    QIcon.fromTheme("list-add"),
                    "Add App to Folder...",
                    self._add_app_to_folder,
                )
                menu.addAction(
                    QIcon.fromTheme("list-remove"), "Remove Folder", self._remove_folder
                )
                menu.exec(event.globalPosition().toPoint())
        else:
            super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        """No-op: DockBar paints us."""

    def toggle_popup(self):
        if self.popup and self.popup.isVisible():
            self.close_popup()
        else:
            self.show_popup()

    def show_popup(self):
        """Show folder popup with app grid (or the empty-folder placeholder)."""
        apps = [
            app
            for desktop_path in self.children
            if (app := parse_desktop_file(desktop_path)) is not None
        ]
        content = FolderPopup(self, apps, self.config)

        from .layer_shell import layer_shell_active

        if layer_shell_active():
            from .overlay_popup import OverlayPopup

            dock_window = self.window()
            anchor = dock_window.local_to_screen(
                self.mapTo(dock_window, self.rect().center())
            )
            self.popup = OverlayPopup(
                content,
                anchor,
                self.screen(),
                placement="above",
                dock_window=dock_window,
            )
            self.popup.closed.connect(lambda: setattr(self, "popup", None))
            _animate_popup_show(content)
            logger.info(f"overlay popup: folder '{self.name}' with {len(apps)} apps")
        else:
            self.popup = content
            icon_pos = self.mapToGlobal(QPoint(0, 0))
            py = icon_pos.y() - content.height() - 10
            if py < self.screen().geometry().top():
                py = icon_pos.y() + self.height() + 10
            content.move(icon_pos.x(), py)
            content.show()
            _animate_popup_show(content)
            logger.info(f"native popup: folder '{self.name}' with {len(apps)} apps")

    def close_popup(self):
        """Close folder popup with slide-down animation."""
        if not self.popup:
            return
        popup_ref = self.popup
        content = getattr(popup_ref, "_content", None) or popup_ref
        self.popup = None
        _animate_popup_hide(content, lambda: _safe_close(popup_ref))


class HomeDirFolderIcon(QWidget):
    """Dock icon representing a filesystem directory (macOS-style).

    Left-click opens the recent-files popup in the configured view mode.
    Right-click shows a context menu to change view, open in file manager,
    or remove the folder from the dock.
    """

    _ICON_MAP: ClassVar[dict[str, str]] = {
        "downloads": "folder-download",
        "documents": "folder-documents",
        "music": "folder-music",
        "pictures": "folder-pictures",
        "videos": "folder-videos",
        "desktop": "user-desktop",
        "templates": "folder-templates",
        "public": "folder-publicshare",
    }

    def __init__(self, folder_path: str, config: DockConfig, view_type: str = "grid"):
        super().__init__()
        self.folder_path = folder_path
        self.config = config
        self.view_type = "fan_stack" if view_type == "accordion" else view_type
        self.popup = None
        self._is_open = False
        self._scanner_thread: FolderScannerThread | None = None
        self.setObjectName("HomeDirFolderIcon")
        self._setup_ui()
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(10_000)
        self._refresh_timer.timeout.connect(self._prefetch_files)
        self._refresh_timer.start()
        self._files: list[Path] = []
        self._prefetch_files()

    def _setup_ui(self):
        name = Path(self.folder_path).name.lower()
        icon_name = self._ICON_MAP.get(name, "folder")
        icon = QIcon.fromTheme(icon_name)
        if icon.isNull():
            icon = QIcon.fromTheme("folder")
        s = self.config.icon_size
        self._pixmap_closed = icon.pixmap(QSize(s, s))
        self._pixmap_open = make_open_folder_pixmap(self._pixmap_closed, s)
        self._pixmap = self._pixmap_closed
        self.setToolTip(Path(self.folder_path).name or self.folder_path)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFixedSize(s, s)
        self.setAcceptDrops(True)
        self.drag_hover = False

    def _dock_bar(self):
        return _find_dock_bar(self)

    def _prefetch_files(self):
        """Start an async scan of the folder; update self._files when done."""
        if self._scanner_thread is not None and self._scanner_thread.isRunning():
            self._scanner_thread.quit()
            self._scanner_thread.wait(500)
        thread = FolderScannerThread(self.folder_path)
        thread.scan_complete.connect(self._on_scan_complete)
        _LIVE_SCANNERS.add(thread)
        thread.finished.connect(lambda t=thread: _LIVE_SCANNERS.discard(t))
        thread.finished.connect(thread.deleteLater)
        self._scanner_thread = thread
        thread.start()

    def _on_scan_complete(self, files: list) -> None:
        self._scanner_thread = None
        self._files = files

    def closeEvent(self, event):
        self._stop_scanner()
        super().closeEvent(event)

    def _stop_scanner(self):
        if self._scanner_thread is not None and self._scanner_thread.isRunning():
            self._scanner_thread.quit()
            self._scanner_thread.wait(500)
        self._scanner_thread = None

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
        if self.popup and self.popup.isVisible():
            self.close_popup()
            self.show_popup()

    def _set_open_state(self, is_open: bool):
        self._is_open = is_open
        self._pixmap = self._pixmap_open if is_open else self._pixmap_closed
        db = self._dock_bar()
        if db is not None:
            db.update()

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
            self._show_popup_overlay(content)
        else:
            self._show_popup_native(content)

    def _show_popup_overlay(self, content):
        from .overlay_popup import OverlayPopup

        dock_window = self.window()
        is_fan = self.view_type == "fan_stack" and hasattr(
            content, "_fan_icon_right_offset"
        )
        if is_fan:
            anchor = dock_window.local_to_screen(
                self.mapTo(dock_window, QPoint(self.width(), self.rect().center().y()))
            )
        else:
            anchor = dock_window.local_to_screen(
                self.mapTo(dock_window, self.rect().center())
            )
        self.popup = OverlayPopup(
            content, anchor, self.screen(), placement="above", dock_window=dock_window
        )
        if is_fan:
            cx = anchor.x() - content._fan_icon_right_offset
            content.move(cx, content.y())

        def _on_closed():
            self._set_open_state(False)
            self.popup = None

        self.popup.closed.connect(_on_closed)
        _animate_popup_show(content)
        self._set_open_state(True)
        logger.info(
            f"overlay popup: home folder '{self.folder_path}' ({self.view_type})"
        )

    def _show_popup_native(self, content):
        self.popup = content
        icon_global = self.mapToGlobal(QPoint(0, 0))
        content.adjustSize()
        is_fan = self.view_type == "fan_stack" and hasattr(
            content, "_fan_icon_right_offset"
        )
        if is_fan:
            px = (icon_global.x() + self.width()) - content._fan_icon_right_offset
        else:
            px = icon_global.x() + self.width() // 2 - content.width() // 2
        py = icon_global.y() - content.height() - 10
        if self.screen() and py < self.screen().geometry().top():
            py = icon_global.y() + self.height() + 10
        content.move(px, py)
        content.show()
        _animate_popup_show(content)
        self._set_open_state(True)
        logger.info(
            f"native popup: home folder '{self.folder_path}' ({self.view_type})"
        )

    def close_popup(self):
        if not self.popup:
            return
        popup_ref = self.popup
        content = getattr(popup_ref, "_content", None) or popup_ref
        self.popup = None

        def _do_close():
            _safe_close(popup_ref)
            self._set_open_state(False)

        _animate_popup_hide(content, _do_close)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat("application/x-linxdock-folder"):
            event.ignore()
            return
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.drag_hover = True
            if self.parent():
                self.parent().update()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat("application/x-linxdock-folder"):
            event.ignore()
            return
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self.drag_hover = False
        if self.parent():
            self.parent().update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self.drag_hover = False
        if self.parent():
            self.parent().update()
        if not event.mimeData().hasUrls():
            event.ignore()
            return
        paths = [
            Path(url.toLocalFile())
            for url in event.mimeData().urls()
            if url.isLocalFile()
        ]
        if not paths:
            event.ignore()
            return
        self._move_files_into(paths)
        event.acceptProposedAction()

    def _move_files_into(self, paths: list[Path]):
        """Move *paths* into this folder (Req 10.1–10.6).

        - Shows Move_Confirmation when ``config.confirm_folder_drop`` is True.
        - On confirm (or if confirmation is disabled), calls ``file_ops.move_into``.
        - Skips same-parent and self-drop silently.
        - Shows a summary dialog for failures/conflicts.
        """
        target_dir = Path(self.folder_path)

        if self.config.confirm_folder_drop:
            if not file_ops.confirm_move(self.window(), paths, f'"{target_dir.name}"'):
                logger.debug(
                    "_move_files_into: user cancelled for '%s'", self.folder_path
                )
                return

        results = file_ops.move_into(paths, target_dir)

        ok = [r for r in results if r.ok]
        failures = [
            r
            for r in results
            if not r.ok
            and r.error
            not in ("Already in target folder", "Source and target are the same")
        ]

        if ok:
            self._prefetch_files()

        if failures:
            self._report_move_failures(failures)

    def _report_move_failures(self, failures):
        """Show a summary dialog for items that could not be moved."""
        from PyQt6.QtWidgets import QMessageBox

        lines = "\n".join(f"  • {r.path.name}: {r.error}" for r in failures)
        msg = QMessageBox(self.window())
        msg.setWindowTitle("Move Failed")
        msg.setText(f"{len(failures)} item(s) could not be moved.")
        msg.setDetailedText(lines)
        msg.setIcon(QMessageBox.Icon.Warning)
        msg.setStandardButtons(QMessageBox.StandardButton.Ok)
        msg.exec()
        logger.warning("_move_files_into: %d failure(s): %s", len(failures), lines)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start_pos = event.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        if not hasattr(self, "_drag_start_pos"):
            return
        from PyQt6.QtWidgets import QApplication

        if (
            event.pos() - self._drag_start_pos
        ).manhattanLength() < QApplication.startDragDistance():
            return
        mime = QMimeData()
        mime.setData(
            "application/x-linxdock-folder",
            QByteArray(f"home:{self.folder_path}".encode("utf-8")),
        )
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(self._pixmap)
        drag.setHotSpot(self._pixmap.rect().center())
        drag.exec(Qt.DropAction.MoveAction)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_popup()
        elif event.button() == Qt.MouseButton.RightButton:
            self._show_context_menu(event.globalPosition().toPoint())
        else:
            super().mouseReleaseEvent(event)

    def _show_context_menu(self, global_pos):
        from .context_menu import _SEP
        from .layer_shell import layer_shell_active

        folder_name = Path(self.folder_path).name
        items = [
            (f'Open "{folder_name}"', lambda: _open_path(self.folder_path), True),
            _SEP,
            ("View: Grid", lambda: self._set_view("grid"), self.view_type != "grid"),
            ("View: List", lambda: self._set_view("list"), self.view_type != "list"),
            (
                "View: Fan Stack",
                lambda: self._set_view("fan_stack"),
                self.view_type != "fan_stack",
            ),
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

    def paintEvent(self, event):
        pass
