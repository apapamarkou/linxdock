"""Folder icon with popup grid."""

import logging
import shutil
import subprocess
from pathlib import Path

from PyQt6.QtCore import (
    QEasingCurve,
    QMimeData,
    QParallelAnimationGroup,
    QPoint,
    QPropertyAnimation,
    QSize,
    Qt,
    QTimer,
    QUrl,
)
from PyQt6.QtGui import QColor, QDrag, QIcon, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QFileIconProvider,
    QGraphicsOpacityEffect,
    QGridLayout,
    QLabel,
    QMenu,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .config import DockConfig
from .desktop_entry import parse_desktop_file
from .folder_scanner_thread import FolderScannerThread
from .icon_theme import get_icon

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Slide-up / slide-down animations (used by all folder popup views)
# ---------------------------------------------------------------------------

_POPUP_SHOW_MS = 520  # ms for the open slide-up  (slower "rising" feel)
_POPUP_HIDE_MS = 420  # ms for the close slide-down (slower "swallowed" feel)
_POPUP_SLIDE_PX = 40  # px the popup travels during open/close


def _animate_popup_show(widget: QWidget, duration: int = _POPUP_SHOW_MS):
    """Slide *widget* up _POPUP_SLIDE_PX px and fade in over *duration* ms.

    Uses OutQuart easing so the popup starts quickly and decelerates into its
    resting position, giving a natural "rising from the dock" feeling.

    The widget must already be positioned at its final geometry before this
    is called.  Keeps a reference to the animation group on the widget so it
    is not garbage-collected before it finishes.
    """
    # Opacity effect
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)

    fade = QPropertyAnimation(effect, b"opacity", widget)
    fade.setDuration(duration)
    fade.setStartValue(0.0)
    fade.setEndValue(1.0)
    fade.setEasingCurve(QEasingCurve.Type.OutQuart)

    # Position slide (start _POPUP_SLIDE_PX px lower than final position)
    start_pos = widget.pos() + QPoint(0, _POPUP_SLIDE_PX)
    end_pos = widget.pos()

    slide = QPropertyAnimation(widget, b"pos", widget)
    slide.setDuration(duration)
    slide.setStartValue(start_pos)
    slide.setEndValue(end_pos)
    slide.setEasingCurve(QEasingCurve.Type.OutQuart)

    group = QParallelAnimationGroup(widget)
    group.addAnimation(fade)
    group.addAnimation(slide)
    # Keep reference alive on the widget
    widget._popup_anim = group
    group.start()


def _animate_popup_hide(widget: QWidget, on_finished, duration: int = _POPUP_HIDE_MS):
    """Slide *widget* down _POPUP_SLIDE_PX px and fade out over *duration* ms, then call *on_finished*.

    Uses InQuart easing so the popup accelerates as it falls, giving a natural
    "swallowed by the dock" feeling.

    Keeps a reference to the animation group on the widget so it is not
    garbage-collected before it finishes.
    """
    # Reuse existing opacity effect if present, otherwise create one
    effect = widget.graphicsEffect()
    if not isinstance(effect, QGraphicsOpacityEffect):
        effect = QGraphicsOpacityEffect(widget)
        effect.setOpacity(1.0)
        widget.setGraphicsEffect(effect)

    fade = QPropertyAnimation(effect, b"opacity", widget)
    fade.setDuration(duration)
    fade.setStartValue(1.0)
    fade.setEndValue(0.0)
    fade.setEasingCurve(QEasingCurve.Type.InQuart)

    end_pos = widget.pos() + QPoint(0, _POPUP_SLIDE_PX)
    start_pos = widget.pos()

    slide = QPropertyAnimation(widget, b"pos", widget)
    slide.setDuration(duration)
    slide.setStartValue(start_pos)
    slide.setEndValue(end_pos)
    slide.setEasingCurve(QEasingCurve.Type.InQuart)

    group = QParallelAnimationGroup(widget)
    group.addAnimation(fade)
    group.addAnimation(slide)
    group.finished.connect(on_finished)
    widget._popup_anim = group
    group.start()


def _drag_file_from_overlay(
    source_widget: QWidget, file_path: Path, pixmap
) -> Qt.DropAction:
    """Start a file URI drag from inside a folder popup (which may be an OverlayPopup).

    Strategy: start the drag while the overlay surface is still alive (so the
    compositor retains a valid pointer serial), then hide the overlay as soon as
    the drag session is established — i.e. once the first actionChanged signal
    fires or via a short single-shot timer.  This unblocks the drop target
    (file manager, etc.) without invalidating the drag session at startup.
    """
    from PyQt6.QtCore import QTimer

    from .overlay_popup import OverlayPopup

    # Find the OverlayPopup ancestor (if any).
    overlay: OverlayPopup | None = None
    w = source_widget.parent()
    while w is not None:
        if isinstance(w, OverlayPopup):
            overlay = w
            break
        w = w.parent()

    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(file_path))])

    drag = QDrag(source_widget)
    drag.setMimeData(mime)
    if pixmap and not pixmap.isNull():
        drag.setPixmap(pixmap)
        drag.setHotSpot(pixmap.rect().center())

    if overlay is not None:
        # Hide the overlay after the drag session is established.  We use two
        # complementary approaches so whichever fires first wins:
        #   1. actionChanged — emitted as soon as the compositor acknowledges the
        #      drag and the cursor enters a window that accepts/rejects it.
        #   2. A 150 ms fallback timer — catches the case where actionChanged
        #      never fires (e.g. no drop target under the cursor at start).
        # In both cases we hide (not close) so the overlay widget is gone from
        # the screen but its resources stay valid for the duration of drag.exec().
        # The overlay is fully closed after drag.exec() returns.
        _hidden = [False]

        def _hide_overlay():
            if not _hidden[0]:
                _hidden[0] = True
                try:
                    overlay.hide()
                except RuntimeError:
                    pass

        drag.actionChanged.connect(lambda _action: _hide_overlay())
        QTimer.singleShot(150, _hide_overlay)

    logger.info("_drag_file_from_overlay: starting drag for %s", file_path)
    result = drag.exec(Qt.DropAction.CopyAction | Qt.DropAction.MoveAction)

    # Full cleanup after the drag session ends.
    if overlay is not None:
        try:
            overlay.close()
        except RuntimeError:
            pass

    return result


class AppTile(QWidget):
    """A visible, clickable app tile used inside folder popups."""

    def __init__(self, app, config: DockConfig, on_launch=None):
        super().__init__()
        self.app_entry = app
        self.config = config
        self._on_launch = on_launch
        self._drag_start_pos = None
        size = config.icon_size
        icon = get_icon(app.icon_name, size)
        self._pixmap = icon.pixmap(QSize(size, size))
        self.setToolTip(app.name)
        self.setFixedSize(size + 16, size + 24)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start_pos = event.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (
            not (event.buttons() & Qt.MouseButton.LeftButton)
            or not self._drag_start_pos
        ):
            return
        if (event.pos() - self._drag_start_pos).manhattanLength() < 8:
            return
        mime = QMimeData()
        mime.setData(
            "application/x-linxdock-reorder",
            self.app_entry.desktop_path.encode("utf-8"),
        )
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(self._pixmap)
        drag.setHotSpot(self._pixmap.rect().center())
        logger.info("AppTile drag start: %s", self.app_entry.name)
        drag.exec(Qt.DropAction.MoveAction | Qt.DropAction.CopyAction)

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
            0,
            size + 2,
            self.width(),
            16,
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            name,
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
        self.setAcceptDrops(True)
        self.drag_hover = False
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

            spawn_dialog(
                "appchooser", [json.dumps(sorted(exclude))], on_result=_add_result
            )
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

    # ------------------------------------------------------------------ #
    #  Drag-and-drop: FolderIcon as a DROP TARGET
    # ------------------------------------------------------------------ #

    def _accept_drop_mime(self, mime) -> bool:
        """Return True if the MIME data is something we can receive."""
        return (
            mime.hasFormat("application/x-linxdock-reorder")
            or mime.hasFormat("application/x-linxdock-pin")
            or mime.hasFormat("application/x-linxpad-desktop-path")
        )

    def dragEnterEvent(self, event):
        if self._accept_drop_mime(event.mimeData()):
            event.acceptProposedAction()
            self.drag_hover = True
            if self.parent():
                self.parent().update()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if self._accept_drop_mime(event.mimeData()):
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
        else:
            event.ignore()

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
                anchor = dock_window.local_to_screen(
                    self.mapTo(dock_window, self.rect().center())
                )
                _show_overlay_menu(items, anchor, self, dock_window=dock_window)
                logger.info("overlay popup: folder context menu")
            else:
                logger.info("native popup: folder context menu")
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
            self.close_popup()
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
            anchor = dock_window.local_to_screen(
                self.mapTo(dock_window, self.rect().center())
            )
            screen = self.screen()
            self.popup = OverlayPopup(
                content, anchor, screen, placement="above", dock_window=dock_window
            )
            self.popup.closed.connect(lambda: setattr(self, "popup", None))
            _animate_popup_show(content)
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
            _animate_popup_show(content)
            logger.info(f"native popup: folder '{self.name}' with {len(apps)} apps")

    def close_popup(self):
        """Close folder popup with slide-down animation."""
        if not self.popup:
            return
        popup_ref = self.popup
        content = getattr(popup_ref, "_content", None) or popup_ref
        self.popup = None  # prevent re-entry

        def _do_close():
            try:
                popup_ref.close()
            except RuntimeError:
                pass

        _animate_popup_hide(content, _do_close)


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
                scroll.setFixedSize(
                    4 * (self.config.icon_size + 28) + 24,
                    5 * (self.config.icon_size + 40),
                )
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

_MAX_FILES = 10  # maximum items shown in list popup (+ 1 arrow row = 11 rows total)
_MAX_FAN_FILES = 9  # maximum items shown in fan stack (+ 1 arrow = 10 rows total)
_GRID_MAX_COLS = 5  # grid is at most 5 columns
_GRID_MAX_ROWS = 5  # grid is at most 5 rows (24 items + 1 arrow = 5×5)
_ICON_PROVIDER = None  # lazy singleton so we don't pay the cost at import time


def _file_icon_provider() -> QFileIconProvider:
    global _ICON_PROVIDER
    if _ICON_PROVIDER is None:
        _ICON_PROVIDER = QFileIconProvider()
    return _ICON_PROVIDER


def _recent_files(
    folder_path: str, n: int = _GRID_MAX_COLS * _GRID_MAX_ROWS
) -> list[Path]:
    """Return up to *n* regular files from *folder_path*, newest first."""
    try:
        p = Path(folder_path)
        if not p.is_dir():
            return []
        entries = []
        for child in p.iterdir():
            if child.name.startswith("."):
                continue  # skip hidden files
            if child.is_file():
                try:
                    entries.append((child.stat().st_mtime, child))
                except OSError:
                    pass
        entries.sort(reverse=True)  # newest first
        return [child for _, child in entries[:n]]
    except OSError:
        return []


def _open_path(path: str):
    """Open a file or directory with the default application via xdg-open."""
    try:
        subprocess.Popen(["xdg-open", path])
        logger.debug("xdg-open %s", path)
    except OSError as exc:
        logger.warning("xdg-open failed for %s: %s", path, exc)


# ---- Open-folder arrow tile ------------------------------------------------


class _OpenFolderArrowTile(QWidget):
    """Arrow tile placed at the top-left of the grid / top of the list.

    Clicking it opens the folder in the default file manager.
    """

    def __init__(self, folder_path: str, tile_size: int, on_open=None, parent=None):
        super().__init__(parent)
        self._folder_path = folder_path
        self._tile_size = tile_size
        self._on_open = on_open
        self._hovered = False
        self.setFixedSize(tile_size + 12, tile_size + 26)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        folder_name = Path(folder_path).name or folder_path
        self.setToolTip(f"Open {folder_name}")
        self.setMouseTracking(True)

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            _open_path(self._folder_path)
            if self._on_open:
                self._on_open()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = self._tile_size
        x = (self.width() - s) // 2

        # Circle background
        bg = QColor(60, 60, 90, 220) if not self._hovered else QColor(90, 90, 140, 255)
        path = QPainterPath()
        path.addEllipse(x, 2, s, s)
        p.fillPath(path, bg)
        p.setPen(QPen(QColor(255, 255, 255, 60), 1.5))
        p.drawPath(path)

        # Up-arrow symbol
        p.setPen(QColor(255, 255, 255, 230))
        f = p.font()
        f.setPixelSize(max(14, int(s * 0.52)))
        p.setFont(f)
        p.drawText(x, 2, s, s, Qt.AlignmentFlag.AlignCenter, "↑")

        # Label
        p.setPen(Qt.GlobalColor.white)
        f2 = p.font()
        f2.setPixelSize(10)
        p.setFont(f2)
        folder_name = Path(self._folder_path).name or self._folder_path
        label = folder_name if len(folder_name) <= 10 else folder_name[:9] + "…"
        p.drawText(
            0,
            s + 4,
            self.width(),
            18,
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            label,
        )
        p.end()


class _OpenFolderArrowRow(QWidget):
    """Arrow row for the top of the list view — mirrors _FileRow layout."""

    _ROW_H = 48

    def __init__(
        self, folder_path: str, icon_size: int = 32, on_open=None, parent=None
    ):
        super().__init__(parent)
        self._folder_path = folder_path
        self._on_open = on_open
        self._icon_size = icon_size
        self._hovered = False
        self.setFixedHeight(self._ROW_H)
        self.setMinimumWidth(360)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        folder_name = Path(folder_path).name or folder_path
        self.setToolTip(f"Open {folder_name}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            _open_path(self._folder_path)
            if self._on_open:
                self._on_open()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = self._icon_size
        y_off = (self._ROW_H - s) // 2

        # Circle
        bg = QColor(60, 60, 90, 180) if not self._hovered else QColor(90, 90, 140, 240)
        path = QPainterPath()
        path.addEllipse(8, y_off, s, s)
        p.fillPath(path, bg)
        p.setPen(QPen(QColor(255, 255, 255, 60), 1.5))
        p.drawPath(path)

        # Up-arrow
        p.setPen(QColor(255, 255, 255, 220))
        f = p.font()
        f.setPixelSize(max(12, int(s * 0.52)))
        p.setFont(f)
        p.drawText(8, y_off, s, s, Qt.AlignmentFlag.AlignCenter, "↑")

        # Folder name text
        folder_name = Path(self._folder_path).name or self._folder_path
        p.setPen(QColor(255, 255, 255, 230 if not self._hovered else 255))
        f2 = p.font()
        f2.setPixelSize(13)
        p.setFont(f2)
        fm = p.fontMetrics()
        max_w = self.width() - s - 20
        name = folder_name
        if max_w > 0 and fm.horizontalAdvance(name) > max_w:
            while len(name) > 1 and fm.horizontalAdvance(name + "…") > max_w:
                name = name[:-1]
            name += "…"
        p.drawText(
            s + 14,
            0,
            self.width() - s - 18,
            self._ROW_H,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            name,
        )
        p.end()


# ---- File tile for the popup ------------------------------------------------


class _FileTile(QWidget):
    """A single file item — painted as icon + truncated filename."""

    def __init__(self, file_path: Path, tile_size: int, on_open=None):
        super().__init__()
        self._path = file_path
        self._tile_size = tile_size
        self._on_open = on_open
        self._drag_start_pos = None
        from PyQt6.QtCore import QFileInfo

        ico = _file_icon_provider().icon(QFileInfo(str(file_path)))
        self._pixmap = ico.pixmap(QSize(tile_size, tile_size))
        self.setFixedSize(tile_size + 12, tile_size + 26)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setToolTip(file_path.name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start_pos = event.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (
            not (event.buttons() & Qt.MouseButton.LeftButton)
            or not self._drag_start_pos
        ):
            return
        if (event.pos() - self._drag_start_pos).manhattanLength() < 8:
            return
        self._drag_start_pos = None
        logger.info("_FileTile drag start: %s", self._path)
        _drag_file_from_overlay(self, self._path, self._pixmap)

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
        p.drawText(
            0,
            s + 4,
            self.width(),
            18,
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            name,
        )
        p.end()


# ---- File row for list / accordion view ------------------------------------


class _FileRow(QWidget):
    """A file shown as a horizontal row: small icon + name."""

    _ROW_H = 48

    def __init__(self, file_path: Path, icon_size: int = 24, on_open=None):
        super().__init__()
        self._path = file_path
        self._on_open = on_open
        self._drag_start_pos = None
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

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start_pos = event.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (
            not (event.buttons() & Qt.MouseButton.LeftButton)
            or not self._drag_start_pos
        ):
            return
        if (event.pos() - self._drag_start_pos).manhattanLength() < 8:
            return
        self._drag_start_pos = None
        logger.info("_FileRow drag start: %s", self._path)
        _drag_file_from_overlay(self, self._path, self._pixmap)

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
        p.drawText(
            s + 14,
            0,
            self.width() - s - 18,
            self._ROW_H,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            name,
        )
        p.end()

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)


# ---- Arc-fan accordion (macOS dock curved fan) ------------------------------
#
# Design (from the macOS reference image):
#
#   ┌─────────────────┐  ┌──────────┐
#   │  Open in Finder │  │  ↩  btn  │   ← top row (header)
#   └─────────────────┘  └──────────┘
#   ┌──────────────┐      ┌────────┐
#   │  label text  │      │  icon  │   ← file row
#   └──────────────┘      └────────┘
#         …
#
# Rules:
#   • All icons are the same size as dock icons, stacked in a STRAIGHT vertical column.
#   • Each label is a SEPARATE dark pill to the LEFT of its icon, with a small gap.
#   • The label pills vary in width per filename — no shared/max width.
#   • There is NO horizontal movement of icons — the curve visual is an illusion
#     created by labels of different natural widths.
#   • The topmost row is an "Open in Finder" header with a circular arrow icon.
#   • Items are ordered newest at the bottom, oldest at the top (above header).

_FAN_H_GAP = 6  # px gap between rows
_FAN_LABEL_PAD_H = 14  # horizontal padding inside label pill
_FAN_LABEL_MAX_W = 220  # max label pill width (longer names get truncated with …)
_FAN_ICON_GAP = 6  # gap between label pill right edge and icon left edge
_FAN_HEADER_BTN = 36  # size of the "Open in Finder" circular button


class _LabelPill(QWidget):
    """Dark rounded pill containing only text. No icon inside.

    Width is capped at _FAN_LABEL_MAX_W; longer text is truncated with '…'.
    """

    def __init__(self, text: str, pill_h: int, on_click=None, parent=None):
        super().__init__(parent)
        self._on_click = on_click
        self._hovered = False

        from PyQt6.QtGui import QFont, QFontMetrics

        f = QFont()
        f.setPixelSize(13)
        fm = QFontMetrics(f)

        # Truncate to fit max width
        inner_max = _FAN_LABEL_MAX_W - _FAN_LABEL_PAD_H * 2
        display = text
        if fm.horizontalAdvance(display) > inner_max:
            while len(display) > 1 and fm.horizontalAdvance(display + "…") > inner_max:
                display = display[:-1]
            display += "…"
        self._text = display
        self._text_w = fm.horizontalAdvance(display)

        pill_w = min(self._text_w + _FAN_LABEL_PAD_H * 2, _FAN_LABEL_MAX_W)
        self.setFixedSize(pill_w, pill_h)

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setToolTip(text)  # show full name on hover

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._on_click:
            self._on_click()
        super().mouseReleaseEvent(event)

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        r = h / 2

        bg = QColor(28, 28, 36, 210) if not self._hovered else QColor(55, 55, 80, 240)
        path = QPainterPath()
        path.addRoundedRect(0, 0, w, h, r, r)
        p.fillPath(path, bg)

        # Subtle border only on hover
        if self._hovered:
            p.setPen(QPen(QColor(255, 255, 255, 80), 1))
            p.drawPath(path)
        else:
            p.setPen(Qt.PenStyle.NoPen)

        p.setPen(QColor(255, 255, 255, 230 if not self._hovered else 255))
        f = p.font()
        f.setPixelSize(13)
        p.setFont(f)
        p.drawText(
            0,
            0,
            w,
            h,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignHCenter,
            self._text,
        )
        p.end()


class _IconWidget(QWidget):
    """Displays a single file icon. Clickable. No background."""

    def __init__(self, file_path: Path, icon_size: int, on_click=None, parent=None):
        super().__init__(parent)
        self._path = file_path
        self._on_click = on_click
        self._hovered = False

        from PyQt6.QtCore import QFileInfo

        ico = _file_icon_provider().icon(QFileInfo(str(file_path)))
        self._pixmap = ico.pixmap(QSize(icon_size, icon_size))

        self.setFixedSize(icon_size, icon_size)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(file_path.name)
        self.setMouseTracking(True)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._on_click:
            self._on_click()
        super().mouseReleaseEvent(event)

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        s = self.width()
        if self._hovered:
            p.setOpacity(0.8)
        p.drawPixmap(0, 0, s, s, self._pixmap)
        p.end()


class _OpenFinderBtn(QWidget):
    """Circular dark button with an arrow icon — 'Open in Finder'."""

    def __init__(self, size: int, on_click=None, parent=None):
        super().__init__(parent)
        self._on_click = on_click
        self._hovered = False
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Open in file manager")
        self.setMouseTracking(True)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._on_click:
            self._on_click()
        super().mouseReleaseEvent(event)

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = self.width()
        s / 2

        # Circle background
        bg = QColor(60, 60, 80, 220) if not self._hovered else QColor(90, 90, 130, 255)
        path = QPainterPath()
        path.addEllipse(0, 0, s, s)
        p.fillPath(path, bg)
        p.setPen(QPen(QColor(255, 255, 255, 60), 1.5))
        p.drawPath(path)

        # Arrow symbol ↩  (curved arrow pointing up-right)
        p.setPen(QColor(255, 255, 255, 220))
        f = p.font()
        f.setPixelSize(int(s * 0.5))
        p.setFont(f)
        p.drawText(0, 0, s, s, Qt.AlignmentFlag.AlignCenter, "↩")
        p.end()


class _ArcFanWidget(QWidget):
    """macOS-style fan stack drawn entirely in paintEvent.

    Each row is painted with a per-row transform:
      • scale   – icons shrink going up  (perspective illusion)
      • x-shift – whole row moves left going up  (arc curve)
      • rotate  – label pill tilts slightly CCW going up

    Hit-testing uses stored row centre rects so clicks still work.

    Bottom row (i=0) = most recent file.  Top = oldest + header.
    """

    # Perspective / curve tuning  ------------------------------------------------
    _SCALE_BOTTOM = 1.00  # scale at i=0 (bottom)
    _SCALE_TOP = 0.78  # scale at topmost file row
    _SHIFT_MAX = 30  # px RIGHTWARD shift of icon column at topmost row
    _ROT_MAX_DEG = 6.0  # max CCW rotation of label pill at topmost file row
    # ---------------------------------------------------------------------------

    def __init__(
        self,
        files: list[Path],
        icon_size: int,
        folder_name: str,
        on_open_folder=None,
        on_open_file=None,
        parent=None,
    ):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setMouseTracking(True)

        self._files = files
        self._base_icon_size = icon_size
        self._folder_name = folder_name
        self._on_open_folder = on_open_folder
        self._on_open_file = on_open_file
        self._hovered_row = -1  # -1=none, 0..n-1=file, n=header
        self._drag_start_pos = None
        self._drag_row_idx = -1

        self.icon_right_offset = 0
        self._rows: list[dict] = []  # precomputed per-row geometry
        self._precompute()

    # ── geometry ────────────────────────────────────────────────────────────

    def _t(self, i: int) -> float:
        """Normalised position: 0 = bottom file row, 1 = topmost file row."""
        n = max(len(self._files) - 1, 1)
        return i / n

    def _row_scale(self, i: int) -> float:
        t = self._t(i)
        return self._SCALE_BOTTOM + (self._SCALE_TOP - self._SCALE_BOTTOM) * t

    def _row_x_shift(self, i: int) -> int:
        """How many px left of the base icon column this row is shifted."""
        t = self._t(i)
        return int(self._SHIFT_MAX * t * t)  # quadratic ease-in

    def _precompute(self):
        """Work out canvas size and store per-row geometry."""
        from PyQt6.QtGui import QFont, QFontMetrics

        base_s = self._base_icon_size
        base_rh = max(36, base_s + 8)  # row height at scale=1
        gap = _FAN_H_GAP

        fm_font = QFont()
        fm_font.setPixelSize(13)
        fm = QFontMetrics(fm_font)

        def _truncate(text: str, max_inner: int) -> str:
            if fm.horizontalAdvance(text) <= max_inner:
                return text
            while len(text) > 1 and fm.horizontalAdvance(text + "…") > max_inner:
                text = text[:-1]
            return text + "…"

        n_files = len(self._files)
        n_files + 1  # +1 header

        # Base icon column right edge at bottom (i=0, shift=0, full scale)
        base_icon_right = _FAN_LABEL_MAX_W + _FAN_ICON_GAP + base_s

        # Canvas must fit the most-shifted row (top): icon shifts right by _SHIFT_MAX
        canvas_w = base_icon_right + self._SHIFT_MAX + 4

        # Alignment offset: right edge of bottom icon (no shift at bottom)
        self.icon_right_offset = base_icon_right

        # Build rows bottom-to-top; accumulate total_h with scaled row heights
        self._rows = []

        rows_tmp = []

        for i in range(n_files):
            fp = self._files[i]
            sc = self._row_scale(i)
            rh = int(base_rh * sc)
            s = int(base_s * sc)
            shift = self._row_x_shift(i)

            # Icon left edge: shifts RIGHT going up (t² ease-in).
            # This curves the stack to the right, with the bottom icon
            # leftmost and upper icons nudging toward the right edge.
            icon_left = base_icon_right - s + shift

            # Label width: use natural text width (NOT scaled) so the fan
            # opens wide at the bottom and narrow at the top.
            label_text = _truncate(fp.name, _FAN_LABEL_MAX_W - _FAN_LABEL_PAD_H * 2)
            lw = min(
                fm.horizontalAdvance(label_text) + _FAN_LABEL_PAD_H * 2,
                _FAN_LABEL_MAX_W,
            )

            rot_deg = self._ROT_MAX_DEG * self._t(i)

            rows_tmp.append(
                {
                    "type": "file",
                    "path": fp,
                    "scale": sc,
                    "row_h": rh,
                    "icon_s": s,
                    "shift": shift,
                    "icon_left": icon_left,
                    "label_text": label_text,
                    "label_w": lw,
                    "rot_deg": rot_deg,
                    "y": 0,  # filled below
                }
            )

        # Header row
        h_text = f"Open in {self._folder_name or 'Folder'}"
        h_text_disp = _truncate(h_text, _FAN_LABEL_MAX_W - _FAN_LABEL_PAD_H * 2)
        h_sc = self._SCALE_TOP * 0.95
        h_rh = int(base_rh * h_sc)
        h_s = _FAN_HEADER_BTN
        h_lw = int(fm.horizontalAdvance(h_text_disp)) + _FAN_LABEL_PAD_H * 2
        h_lw = min(h_lw, _FAN_LABEL_MAX_W)
        rows_tmp.append(
            {
                "type": "header",
                "path": None,
                "scale": h_sc,
                "row_h": h_rh,
                "icon_s": h_s,
                "shift": 0,
                "icon_left": base_icon_right - h_s + self._SHIFT_MAX,
                "label_text": h_text_disp,
                "label_w": h_lw,
                "rot_deg": self._ROT_MAX_DEG * 1.1,
                "y": 0,
            }
        )

        # Assign y positions (bottom-to-top: row 0 at bottom)
        total_h = gap
        for row in rows_tmp:
            total_h += row["row_h"] + gap

        y = gap
        for row in reversed(rows_tmp):  # top row gets smallest y
            row["y"] = y
            y += row["row_h"] + gap

        # Store with index 0 = bottom (file rows in original order, header last)
        self._rows = rows_tmp  # index 0=bottom file, -1=header

        self.setFixedSize(canvas_w, total_h)

    # ── painting ─────────────────────────────────────────────────────────────

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        for idx, row in enumerate(self._rows):
            hovered = idx == self._hovered_row
            self._paint_row(p, row, hovered)

        p.end()

    def _paint_row(self, p: QPainter, row: dict, hovered: bool):
        y = row["y"]
        rh = row["row_h"]
        s = row["icon_s"]
        lw = row["label_w"]
        rot = row["rot_deg"]
        row["scale"]
        il = row["icon_left"]
        label = row["label_text"]
        is_hdr = row["type"] == "header"

        row_cy = y + rh // 2

        # ── Label pill ──────────────────────────────────────────────────────
        # Fixed pill height (not scaled) so labels stay readable at top rows.
        pill_h = 32
        pill_rx = il - _FAN_ICON_GAP
        pill_lx = pill_rx - lw
        pill_ty = row_cy - pill_h // 2

        p.save()
        pcx = pill_lx + lw / 2
        pcy = pill_ty + pill_h / 2
        p.translate(pcx, pcy)
        p.rotate(rot)
        p.translate(-pcx, -pcy)

        bg = QColor(28, 28, 36, 210) if not hovered else QColor(55, 55, 80, 245)
        pill_path = QPainterPath()
        pr = pill_h / 2
        pill_path.addRoundedRect(pill_lx, pill_ty, lw, pill_h, pr, pr)
        p.fillPath(pill_path, bg)
        if hovered:
            p.setPen(QPen(QColor(255, 255, 255, 80), 1))
            p.drawPath(pill_path)
        else:
            p.setPen(Qt.PenStyle.NoPen)

        p.setPen(QColor(255, 255, 255, 230 if not hovered else 255))
        f = p.font()
        f.setPixelSize(13)  # fixed font size — labels don't scale
        p.setFont(f)
        p.drawText(
            int(pill_lx),
            int(pill_ty),
            lw,
            pill_h,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignHCenter,
            label,
        )
        p.restore()

        # ── Icon / button ────────────────────────────────────────────────────
        ix = il
        iy = row_cy - s // 2
        icx = ix + s / 2
        icy = iy + s / 2

        if is_hdr:
            p.save()
            p.translate(icx, icy)
            p.rotate(rot)
            p.translate(-icx, -icy)
            cpath = QPainterPath()
            cpath.addEllipse(ix, iy, s, s)
            cbg = QColor(60, 60, 80, 220) if not hovered else QColor(90, 90, 130, 255)
            p.fillPath(cpath, cbg)
            p.setPen(QPen(QColor(255, 255, 255, 80), 1.5))
            p.drawPath(cpath)
            p.setPen(QColor(255, 255, 255, 220))
            f2 = p.font()
            f2.setPixelSize(max(10, int(s * 0.5)))
            p.setFont(f2)
            p.drawText(ix, iy, s, s, Qt.AlignmentFlag.AlignCenter, "↩")
            p.restore()
        else:
            if row.get("_pixmap") is None:
                from PyQt6.QtCore import QFileInfo

                ico = _file_icon_provider().icon(QFileInfo(str(row["path"])))
                row["_pixmap"] = ico.pixmap(
                    QSize(self._base_icon_size, self._base_icon_size)
                )
            px_map = row["_pixmap"]
            p.save()
            p.translate(icx, icy)
            p.rotate(rot)
            p.translate(-icx, -icy)
            p.setOpacity(0.75 if hovered else 1.0)
            p.drawPixmap(ix, iy, s, s, px_map)
            p.restore()

    # ── hit testing ──────────────────────────────────────────────────────────

    def _row_at(self, pos) -> int:
        """Return row index (0=bottom file, len=header) or -1."""
        for idx, row in enumerate(self._rows):
            if row["y"] <= pos.y() <= row["y"] + row["row_h"]:
                return idx
        return -1

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start_pos = event.pos()
            self._drag_row_idx = self._row_at(event.pos())
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        # Hover highlight tracking
        idx = self._row_at(event.pos())
        if idx != self._hovered_row:
            self._hovered_row = idx
            self.update()
            self.setCursor(
                Qt.CursorShape.PointingHandCursor
                if idx >= 0
                else Qt.CursorShape.ArrowCursor
            )

        # Drag initiation — only for file rows (not the header)
        if (
            event.buttons() & Qt.MouseButton.LeftButton
            and self._drag_start_pos is not None
            and self._drag_row_idx >= 0
            and (event.pos() - self._drag_start_pos).manhattanLength() >= 8
        ):
            row = self._rows[self._drag_row_idx]
            if row["type"] == "file":
                # Ensure pixmap is loaded (it's lazy in paintEvent)
                if row.get("_pixmap") is None:
                    from PyQt6.QtCore import QFileInfo

                    ico = _file_icon_provider().icon(QFileInfo(str(row["path"])))
                    row["_pixmap"] = ico.pixmap(
                        QSize(self._base_icon_size, self._base_icon_size)
                    )
                logger.info("_ArcFanWidget drag start: %s", row["path"])
                # Reset drag state before exec so a release doesn't double-fire
                self._drag_start_pos = None
                self._drag_row_idx = -1
                _drag_file_from_overlay(self, row["path"], row["_pixmap"])
                return

        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hovered_row = -1
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(event)
            return
        idx = self._row_at(event.pos())
        if idx < 0:
            return
        row = self._rows[idx]
        if row["type"] == "header":
            if self._on_open_folder:
                self._on_open_folder()
        else:
            _open_path(str(row["path"]))
            if self._on_open_file:
                self._on_open_file()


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
    """macOS-style folder popup: fan stack, list, or grid of recent files."""

    # view_type: "grid" | "list" | "fan_stack"
    def __init__(
        self,
        parent_icon: "HomeDirFolderIcon",
        files: list[Path],
        config: DockConfig,
        view_type: str = "grid",
    ):
        super().__init__(None, Qt.WindowType.FramelessWindowHint)
        self._parent_icon = parent_icon
        self._files = files  # already sorted newest→oldest, oldest last
        self._config = config
        # Accept legacy "accordion" token from saved configs
        self._view_type = "fan_stack" if view_type == "accordion" else view_type
        self.setObjectName("HomeFolderPopup")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(_POPUP_STYLE)
        self._build()

    # -- building UI ----------------------------------------------------------

    def _build(self):
        # Fan stack mode uses a bare transparent arc fan — no backdrop box,
        # no header, matching the macOS dock fan appearance.
        if self._view_type == "fan_stack":
            outer = QVBoxLayout(self)
            outer.setContentsMargins(0, 0, 0, 0)
            outer.setSpacing(0)
            if not self._files:
                lbl = QLabel("No files in this folder")
                lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lbl.setStyleSheet("color: rgba(255,255,255,120); padding: 16px;")
                outer.addWidget(lbl)
            else:
                outer.addWidget(self._build_fan_stack())
            self.adjustSize()
            return

        # Grid / list: standard backdrop box with header
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(4)

        if not self._files:
            lbl = QLabel("No files in this folder")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setStyleSheet("color: rgba(255,255,255,120); padding: 16px;")
            outer.addWidget(lbl)
        elif self._view_type == "grid":
            outer.addWidget(self._build_grid())
        else:
            outer.addWidget(self._build_list())

        self.adjustSize()

    def _close_self(self):
        self._parent_icon.close_popup()

    def _open_in_manager(self):
        _open_path(self._parent_icon.folder_path)
        self._close_self()

    def _build_grid(self) -> QWidget:
        """Up to 5×5 grid of file tiles; top-left cell is the open-folder arrow (24 items max)."""
        host = QWidget()
        host.setObjectName("HFGrid")
        host.setStyleSheet(
            "QWidget#HFGrid { background-color: rgba(28, 28, 44, 245);"
            " border-radius: 12px; border: 1px solid rgba(255,255,255,50); }"
        )
        cols = _GRID_MAX_COLS
        tile_size = self._config.icon_size
        layout = QGridLayout(host)
        layout.setSpacing(10)
        layout.setContentsMargins(12, 12, 12, 12)

        # Top-left cell (0,0): open-folder arrow
        arrow = _OpenFolderArrowTile(
            self._parent_icon.folder_path, tile_size, on_open=self._close_self
        )
        layout.addWidget(arrow, 0, 0)

        # Files fill remaining cells — cap at (cols*rows - 1) items so the
        # arrow always occupies the first slot.
        max_items = _GRID_MAX_COLS * _GRID_MAX_ROWS - 1
        # Newest→oldest ordering already in self._files; show oldest at top
        display = list(reversed(self._files[:max_items]))
        for idx, f in enumerate(display):
            cell_idx = idx + 1  # skip slot 0 (arrow)
            row, col = divmod(cell_idx, cols)
            tile = _FileTile(f, tile_size, on_open=self._close_self)
            layout.addWidget(tile, row, col)
        return host

    def _build_list(self) -> QWidget:
        """Vertical list — open-folder arrow on top, then up to 9 file rows, newest first."""
        host = QWidget()
        host.setObjectName("HFList")
        host.setStyleSheet(
            "QWidget#HFList { background-color: rgba(28, 28, 44, 245);"
            " border-radius: 12px; border: 1px solid rgba(255,255,255,50); }"
        )
        layout = QVBoxLayout(host)
        layout.setSpacing(2)
        layout.setContentsMargins(6, 6, 6, 6)

        # Arrow row at the top
        arrow_row = _OpenFolderArrowRow(
            self._parent_icon.folder_path, icon_size=32, on_open=self._close_self
        )
        layout.addWidget(arrow_row)

        sep = QWidget()
        sep.setFixedHeight(1)
        sep.setStyleSheet("background: rgba(255,255,255,40);")
        layout.addWidget(sep)

        for f in self._files[:_MAX_FILES]:  # newest first, max 10
            row = _FileRow(f, icon_size=32, on_open=self._close_self)
            layout.addWidget(row)
        return host

    def _build_fan_stack(self) -> QWidget:
        """macOS-style fan stack: label pills left, icons right, header at top."""
        folder_name = (
            Path(self._parent_icon.folder_path).name or self._parent_icon.folder_path
        )
        fan = _ArcFanWidget(
            files=self._files[:_MAX_FAN_FILES],
            icon_size=self._config.icon_size,
            folder_name=folder_name,
            on_open_folder=self._open_in_manager,
            on_open_file=self._close_self,
        )
        self._fan_icon_right_offset = fan.icon_right_offset
        return fan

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
        # Accept legacy "accordion" token from saved configs
        self.view_type = "fan_stack" if view_type == "accordion" else view_type
        self.popup = None
        self._is_open = False  # tracks whether the popup is currently shown
        self._scanner_thread: FolderScannerThread | None = None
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
            "music": "folder-music",
            "pictures": "folder-pictures",
            "videos": "folder-videos",
            "desktop": "user-desktop",
            "templates": "folder-templates",
            "public": "folder-publicshare",
        }
        icon_name = icon_map.get(name, "folder")
        icon = QIcon.fromTheme(icon_name)
        if icon.isNull():
            icon = QIcon.fromTheme("folder")
        s = self.config.icon_size
        self._pixmap_closed = icon.pixmap(QSize(s, s))
        # Build an "open" pixmap: the folder icon with a small up-arrow overlay
        self._pixmap_open = self._make_open_pixmap(self._pixmap_closed, s)
        self._pixmap = self._pixmap_closed
        self.setToolTip(Path(self.folder_path).name or self.folder_path)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFixedSize(s, s)
        self.setAcceptDrops(True)
        self.drag_hover = False
        logger.debug(f"HomeDirFolderIcon created for {self.folder_path}")

    @staticmethod
    def _make_open_pixmap(base_pixmap, size: int):
        """Return a copy of *base_pixmap* with a small arrow badge overlaid."""
        from PyQt6.QtGui import QPixmap

        result = QPixmap(size, size)
        result.fill(Qt.GlobalColor.transparent)
        p = QPainter(result)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Base folder icon, slightly dimmed
        p.setOpacity(0.85)
        p.drawPixmap(0, 0, size, size, base_pixmap)
        p.setOpacity(1.0)
        # Arrow badge — dark circle in bottom-right quadrant
        badge_r = max(8, size // 4)
        bx = size - badge_r * 2 - 1
        by = size - badge_r * 2 - 1
        path = QPainterPath()
        path.addEllipse(bx, by, badge_r * 2, badge_r * 2)
        p.fillPath(path, QColor(60, 120, 200, 240))
        p.setPen(QPen(QColor(255, 255, 255, 180), 1.0))
        p.drawPath(path)
        p.setPen(QColor(255, 255, 255, 255))
        f = p.font()
        f.setPixelSize(max(8, int(badge_r * 1.1)))
        p.setFont(f)
        p.drawText(bx, by, badge_r * 2, badge_r * 2, Qt.AlignmentFlag.AlignCenter, "↑")
        p.end()
        return result

    def _prefetch_files(self):
        """Start an async scan of the folder; update self._files when done."""
        # Stop any in-flight scan before starting a new one
        if self._scanner_thread is not None and self._scanner_thread.isRunning():
            self._scanner_thread.quit()
            self._scanner_thread.wait(500)

        thread = FolderScannerThread(self.folder_path)
        thread.scan_complete.connect(self._on_scan_complete)
        # Keep the thread alive until it finishes, then release it
        thread.finished.connect(thread.deleteLater)
        self._scanner_thread = thread
        thread.start()
        logger.debug(
            "HomeDirFolderIcon: started FolderScannerThread for %s", self.folder_path
        )

    def _on_scan_complete(self, files: list) -> None:
        """Slot called on the main thread when the background scan finishes."""
        self._scanner_thread = None
        self._files = files
        logger.debug(
            "HomeDirFolderIcon: scan complete for %s — %d files",
            self.folder_path,
            len(files),
        )

    def closeEvent(self, event):
        """Stop the background scanner thread on widget close."""
        self._stop_scanner()
        super().closeEvent(event)

    def _stop_scanner(self):
        """Gracefully stop any running scanner thread."""
        if self._scanner_thread is not None and self._scanner_thread.isRunning():
            self._scanner_thread.quit()
            self._scanner_thread.wait(500)
        self._scanner_thread = None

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

    def _set_open_state(self, is_open: bool):
        """Update the dock icon to reflect whether the popup is open."""
        self._is_open = is_open
        self._pixmap = self._pixmap_open if is_open else self._pixmap_closed
        # Ask DockBar to repaint so the new pixmap shows
        db = self._dock_bar()
        if db is not None:
            db.update()

    def show_popup(self):
        self._prefetch_files()
        content = HomeFolderPopup(self, self._files, self.config, self.view_type)

        from .layer_shell import layer_shell_active

        if layer_shell_active():
            from .overlay_popup import OverlayPopup

            dock_window = self.window()

            if self.view_type == "fan_stack" and hasattr(
                content, "_fan_icon_right_offset"
            ):
                # Anchor at the dock icon's right edge so OverlayPopup places
                # the fan's icon column directly above the dock folder icon.
                offset = content._fan_icon_right_offset
                QPoint(
                    self.width() - (offset - content.width()), self.rect().center().y()
                )
                anchor = dock_window.local_to_screen(
                    self.mapTo(
                        dock_window, QPoint(self.width(), self.rect().center().y())
                    )
                )
                screen = self.screen()
                self.popup = OverlayPopup(
                    content, anchor, screen, placement="above", dock_window=dock_window
                )
                # Re-position content so its icon column aligns with dock icon right edge
                cx = anchor.x() - offset
                content.move(cx, content.y())
            else:
                anchor = dock_window.local_to_screen(
                    self.mapTo(dock_window, self.rect().center())
                )
                screen = self.screen()
                self.popup = OverlayPopup(
                    content, anchor, screen, placement="above", dock_window=dock_window
                )

            def _on_closed():
                self._set_open_state(False)
                self.popup = None

            self.popup.closed.connect(_on_closed)
            _animate_popup_show(content)
            self._set_open_state(True)
            logger.info(
                f"overlay popup: home folder '{self.folder_path}' ({self.view_type})"
            )
        else:
            self.popup = content
            icon_global = self.mapToGlobal(QPoint(0, 0))
            content.adjustSize()
            # Fan stack: align icon column right edge with dock folder icon right edge.
            if self.view_type == "fan_stack" and hasattr(
                content, "_fan_icon_right_offset"
            ):
                px = (icon_global.x() + self.width()) - content._fan_icon_right_offset
            else:
                px = icon_global.x() + self.width() // 2 - content.width() // 2
            py = icon_global.y() - content.height() - 10
            if self.screen():
                sg = self.screen().geometry()
                if py < sg.top():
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
        self.popup = None  # prevent re-entry

        def _do_close():
            try:
                popup_ref.close()
            except RuntimeError:
                pass
            self._set_open_state(False)

        _animate_popup_hide(content, _do_close)

    # -- drag-and-drop: HomeDirFolderIcon as a DROP TARGET --------------------

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.drag_hover = True
            if self.parent():
                self.parent().update()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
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

        action = event.proposedAction()
        dest = Path(self.folder_path)
        copied = []
        for url in event.mimeData().urls():
            src = url.toLocalFile()
            if not src:
                continue
            src_path = Path(src)
            dst_path = dest / src_path.name
            # Avoid clobbering: if name exists, insert a numeric suffix.
            if dst_path.exists() and dst_path.resolve() != src_path.resolve():
                stem, suffix = dst_path.stem, dst_path.suffix
                n = 1
                while dst_path.exists():
                    dst_path = dest / f"{stem} ({n}){suffix}"
                    n += 1
            try:
                if action == Qt.DropAction.MoveAction:
                    shutil.move(str(src_path), str(dst_path))
                    logger.info("Moved %s → %s", src_path, dst_path)
                else:
                    if src_path.is_dir():
                        shutil.copytree(str(src_path), str(dst_path))
                    else:
                        shutil.copy2(str(src_path), str(dst_path))
                    logger.info("Copied %s → %s", src_path, dst_path)
                copied.append(str(dst_path))
            except (OSError, shutil.Error) as exc:
                logger.error("Drop copy/move failed for %s: %s", src, exc)

        if copied:
            # Refresh the cached file list so the popup reflects the new contents.
            self._prefetch_files()
            event.acceptProposedAction()
        else:
            event.ignore()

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
        def _set_grid():
            self._set_view("grid")

        def _set_list():
            self._set_view("list")

        def _set_fan_stack():
            self._set_view("fan_stack")

        def _open_mgr():
            _open_path(self.folder_path)

        from .context_menu import _SEP

        items = [
            (f'Open "{Path(self.folder_path).name}"', _open_mgr, True),
            _SEP,
            ("View: Grid", _set_grid, self.view_type != "grid"),
            ("View: List", _set_list, self.view_type != "list"),
            ("View: Fan Stack", _set_fan_stack, self.view_type != "fan_stack"),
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
