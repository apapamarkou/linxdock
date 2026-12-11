"""Trash icon with drag-accept."""

import logging
import os
import subprocess
from pathlib import Path

from PyQt6.QtCore import QFileSystemWatcher, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from .config import DockConfig
from .trash_scanner_thread import TrashScannerThread

logger = logging.getLogger(__name__)


class TrashIcon(QWidget):
    """Trash icon (always at dock end)."""

    files_trashed = pyqtSignal(list)

    def __init__(self, config: DockConfig):
        super().__init__()
        self.config = config
        self.setObjectName("TrashIcon")
        self.drag_hover = False
        self._scanner: TrashScannerThread | None = None
        self._trash_is_empty: bool = True
        self.setup_ui()
        self.setup_trash_watcher()

    def setup_ui(self):
        """Load pixmap; transparent hit-test widget."""
        self.setAcceptDrops(True)
        self.setToolTip("Trash")
        self._pixmap = QIcon.fromTheme("user-trash").pixmap(
            QSize(self.config.icon_size, self.config.icon_size)
        )
        self.update_icon()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFixedSize(self.config.icon_size, self.config.icon_size)
        logger.debug("TrashIcon created")

    def update_icon(self):
        """Trigger an async trash scan; icon updates when scan_complete fires."""
        self._start_scanner()

    def stop_scanner(self) -> None:
        """Stop and join the scanner thread (idempotent).

        Waits without a timeout: the scan is a quick directory listing, and a
        QThread must never be destroyed while still running.
        """
        scanner = self._scanner
        if scanner is None:
            return
        try:
            scanner.scan_complete.disconnect()
        except TypeError:
            pass
        scanner.quit()
        scanner.wait()
        self._scanner = None

    def _start_scanner(self):
        """Start a TrashScannerThread, replacing any in-flight scan."""
        self.stop_scanner()
        self._scanner = TrashScannerThread()
        self._scanner.scan_complete.connect(self._on_scan_complete)
        self._scanner.start()

    def _on_scan_complete(self, is_empty: bool) -> None:
        """Slot called by TrashScannerThread when the scan finishes."""
        self._trash_is_empty = is_empty
        icon_name = "user-trash" if is_empty else "user-trash-full"
        icon = QIcon.fromTheme(icon_name)
        self._pixmap = icon.pixmap(QSize(self.config.icon_size, self.config.icon_size))
        self.update()
        logger.debug("Trash icon updated: %s", icon_name)

    def is_trash_empty(self) -> bool:
        """Return the last known trash-empty state (cached from most recent scan)."""
        return self._trash_is_empty

    def open_trash(self):
        """Open the trash in the default file manager."""
        try:
            env = os.environ.copy()
            env.pop("QT_WAYLAND_SHELL_INTEGRATION", None)
            subprocess.Popen(["xdg-open", "trash:///"], env=env)
            logger.info("Opened trash via xdg-open")
        except FileNotFoundError:
            # xdg-open not available; fall back to Qt
            from PyQt6.QtCore import QUrl
            from PyQt6.QtGui import QDesktopServices

            QDesktopServices.openUrl(QUrl("trash:///"))
            logger.info("Opened trash via QDesktopServices (xdg-open not found)")

    def empty_trash(self):
        """Ask for confirmation then permanently delete all trash items."""
        from .layer_shell import layer_shell_active

        if layer_shell_active():
            # In-process dialogs become fullscreen layer surfaces on Wayland;
            # run the confirmation + gio call in a child process.
            from .dialog_runner import spawn_dialog

            def _on_result(success):
                # Drop the process reference now that we have the result.
                self._empty_trash_proc = None
                if success:
                    logger.info("Trash emptied successfully (via dialog_runner)")
                    self.update_icon()

            # Keep a reference so the QProcess isn't garbage-collected before
            # it finishes and can fire its finished signal.
            self._empty_trash_proc = spawn_dialog(
                "confirm_empty_trash", on_result=_on_result
            )
        else:
            from PyQt6.QtWidgets import QMessageBox

            msg = QMessageBox(self.window())
            msg.setWindowTitle("Empty Trash")
            msg.setText("Permanently delete all items in the Trash?")
            msg.setInformativeText("This action cannot be undone.")
            msg.setIcon(QMessageBox.Icon.Warning)
            msg.setStandardButtons(
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel
            )
            msg.setDefaultButton(QMessageBox.StandardButton.Cancel)
            if msg.exec() != QMessageBox.StandardButton.Yes:
                return
            self._do_empty_trash_direct()

    def _do_empty_trash_direct(self):
        """Empty trash directly (X11 path): gio first, manual fallback."""
        import shutil

        try:
            result = subprocess.run(
                ["gio", "trash", "--empty"],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            if result.returncode == 0:
                logger.info("Trash emptied via gio")
                self.update_icon()
                return
            logger.warning(
                "gio trash --empty failed (%d): %s",
                result.returncode,
                result.stderr.strip(),
            )
        except (subprocess.TimeoutExpired, FileNotFoundError) as e:
            logger.warning("gio trash --empty unavailable: %s", e)

        trash_root = Path.home() / ".local/share/Trash"
        errors = []
        for subdir in ("files", "info"):
            target = trash_root / subdir
            if not target.exists():
                continue
            for entry in target.iterdir():
                try:
                    if entry.is_dir() and not entry.is_symlink():
                        shutil.rmtree(entry)
                    else:
                        entry.unlink()
                except OSError as exc:
                    errors.append(str(exc))
                    logger.error("Failed to delete %s: %s", entry, exc)

        if errors:
            logger.error("Empty trash completed with %d error(s)", len(errors))
        else:
            logger.info("Trash emptied via manual fallback")
        self.update_icon()

    def dragEnterEvent(self, event):
        """Accept local file drops and app reorder drops."""
        mime = event.mimeData()
        has_local_files = mime.hasUrls() and any(
            url.isLocalFile() for url in mime.urls()
        )
        if has_local_files or mime.hasFormat("application/x-linxdock-reorder"):
            event.acceptProposedAction()
            # Only show the hover ring for local file drops; reorder drag hover
            # is managed by the DockBar so it only activates when the cursor is
            # actually over the TrashIcon geometry (Req 3.3).
            if has_local_files:
                self.drag_hover = True
                self.update()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        """Continue accepting drag."""
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        """Clear hover state."""
        self.drag_hover = False
        self.update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        """Handle file/app drop."""
        mime = event.mimeData()

        if mime.hasUrls():
            # Filter to local files only (Req 9 — ignore non-local URIs)
            paths = [
                Path(url.toLocalFile()) for url in mime.urls() if url.isLocalFile()
            ]
            if paths:
                self.move_files_to_trash(paths)
            event.acceptProposedAction()

        elif mime.hasFormat("application/x-linxdock-reorder"):
            # Unpin app
            desktop_path = bytes(mime.data("application/x-linxdock-reorder")).decode(
                "utf-8"
            )
            self.unpin_app(desktop_path)
            event.acceptProposedAction()

        else:
            event.ignore()

        self.drag_hover = False
        self.update()

    def move_files_to_trash(self, paths: list[Path | str]):
        """Move *paths* to trash, showing a confirmation dialog when configured.

        Implements Req 9.1–9.4:
        - If ``config.confirm_trash_drop`` is True, show a Move_Confirmation
          dialog naming the items (Req 9.1).
        - On confirm, move items to trash (Req 9.2).
        - On cancel, leave items unchanged (Req 9.3).
        - If ``config.confirm_trash_drop`` is False, move without asking (Req 9.4).

        Only local file/directory paths are accepted; non-local URIs should be
        filtered before calling this method.
        """
        from .file_ops import confirm_move, move_to_trash

        path_objs = [Path(p) for p in paths]

        if self.config.confirm_trash_drop:
            if not confirm_move(self.window(), path_objs, "Trash"):
                logger.debug("move_files_to_trash: user cancelled")
                return

        results = move_to_trash(path_objs)

        trashed = [r.path for r in results if r.ok]
        failures = [r for r in results if not r.ok]

        if trashed:
            self.files_trashed.emit([str(p) for p in trashed])

        if failures:
            self._report_trash_failures(failures)

    def _report_trash_failures(self, failures):
        """Show a summary dialog for items that could not be trashed."""
        from PyQt6.QtWidgets import QMessageBox

        lines = "\n".join(f"  • {r.path.name}: {r.error}" for r in failures)
        msg = QMessageBox(self.window())
        msg.setWindowTitle("Move to Trash Failed")
        msg.setText(f"{len(failures)} item(s) could not be moved to Trash.")
        msg.setDetailedText(lines)
        msg.setIcon(QMessageBox.Icon.Warning)
        msg.setStandardButtons(QMessageBox.StandardButton.Ok)
        msg.exec()
        logger.warning("move_files_to_trash: %d failure(s): %s", len(failures), lines)

    def unpin_app(self, desktop_path: str):
        """Unpin app from dock.

        Args:
            desktop_path: .desktop file path
        """
        # Get parent DockBar
        if self.parent() and hasattr(self.parent(), "unpin_app"):
            self.parent().unpin_app(desktop_path)
            logger.info(f"Unpinned app via trash drop: {desktop_path}")

    def setup_trash_watcher(self):
        """Watch trash directory for changes."""
        self.trash_watcher = QFileSystemWatcher()
        trash_path = Path.home() / ".local/share/Trash/files"
        trash_path.mkdir(parents=True, exist_ok=True)
        self.trash_watcher.addPath(str(trash_path))
        import weakref

        _ref = weakref.ref(self)

        def _on_dir_changed(_path=None):
            obj = _ref()
            if obj is not None:
                obj._start_scanner()

        self.trash_watcher.directoryChanged.connect(_on_dir_changed)
        # Kick off an initial async scan so the icon reflects the current state.
        self._start_scanner()

    def closeEvent(self, event):
        """Stop any running scanner thread before closing."""
        self.stop_scanner()
        super().closeEvent(event)

    def contextMenuEvent(self, event):
        self._show_context_menu(event.globalPos())

    def _show_context_menu(self, global_pos):
        from .context_menu import create_trash_context_menu

        menu = create_trash_context_menu(self)
        if menu is not None:
            menu.exec(global_pos)

    def paintEvent(self, event):
        """No-op: DockBar paints us. Draw hover ring only."""
        if self.drag_hover:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor(243, 139, 168, 160), 3))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            s = self.config.icon_size
            r = s // 2 + 4
            painter.drawEllipse(s // 2 - r, s // 2 - r, r * 2, r * 2)
