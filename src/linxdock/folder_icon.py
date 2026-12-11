"""Folder icon widgets (home-directory folder)."""

import logging
from pathlib import Path
from typing import ClassVar

from PyQt6.QtCore import (
    QByteArray,
    QMimeData,
    QPoint,
    QSize,
    Qt,
    QTimer,
    pyqtProperty,
)
from PyQt6.QtGui import QDrag, QIcon
from PyQt6.QtWidgets import QMenu, QWidget

from .config import DockConfig
from .inline_tooltip import install_tooltip
from . import file_ops as file_ops  # noqa: PLC0414 – re-exported for testing
from .folder_popup import (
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

    def __init__(
        self, folder_path: str, config: DockConfig, view_type: str = "fan_stack"
    ):
        super().__init__()
        self.folder_path = folder_path
        self.config = config
        self.view_type = "fan_stack" if view_type == "accordion" else view_type
        self.popup = None
        self._is_open = False
        self._scanner_thread: FolderScannerThread | None = None
        self.setObjectName("HomeDirFolderIcon")
        self._poof_progress = 0.0
        self.poof_animation = None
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
        install_tooltip(
            self, Path(self.folder_path).name or self.folder_path, host_is_parent=True
        )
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

        popup = self.popup

        def _on_closed():
            # Ignore a stale overlay finishing after a newer popup opened.
            if self.popup is popup or self.popup is None:
                self._set_open_state(False)
                self.popup = None

        popup.closed.connect(_on_closed)
        popup.dismiss_handler = self.close_popup
        _animate_popup_show(content, start_signal=popup.first_painted)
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
            content._drawer_down = True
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

        if hasattr(popup_ref, "dismiss_handler"):
            popup_ref.dismiss_handler = None

        def _do_close():
            _safe_close(popup_ref)
            if self.popup is None:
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
        """Move *paths* into this folder.

        Calls ``file_ops.move_into``, skips same-parent and self-drop silently,
        and shows a summary dialog for failures/conflicts.
        """
        target_dir = Path(self.folder_path)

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
        payload = f"home:{self.folder_path}"
        dock = self._dock_bar()
        if dock is not None:
            dock._drag_left_dock_path = None
        drag.exec(Qt.DropAction.MoveAction)
        # Dropped outside the dock: remove the folder with a fog poof.
        if dock is not None and dock._drag_left_dock_path == payload:
            dock._drag_left_dock_path = None
            self._play_poof(dock)

    @pyqtProperty(float)
    def poofProgress(self) -> float:
        return self._poof_progress

    @poofProgress.setter
    def poofProgress(self, value: float):
        self._poof_progress = value
        dock = self._dock_bar()
        if dock is not None:
            dock.update()

    def _play_poof(self, dock):
        from .animations import create_poof_animation

        folder_path = self.folder_path
        anim = create_poof_animation(self)

        def _done():
            self._poof_progress = 0.0
            self.poof_animation = None
            dock.remove_home_folder(folder_path)

        anim.finished.connect(_done)
        self.poof_animation = anim
        anim.start()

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
