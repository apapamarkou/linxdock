"""Context menu creation."""

import logging
import os

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

logger = logging.getLogger(__name__)

# Separator sentinel
_SEP = object()


def _clean_env() -> dict:
    """Return os.environ copy without layer-shell vars so child processes are unaffected."""
    env = os.environ.copy()
    env.pop("QT_WAYLAND_SHELL_INTEGRATION", None)
    return env


def _dock_bar_of(widget) -> "object | None":
    """Find the DockBar ancestor of a widget (or the widget itself)."""
    if hasattr(widget, "_icon_slots"):
        return widget
    w = widget
    while w is not None:
        if hasattr(w, "_icon_slots"):
            return w
        w = w.parent() if hasattr(w, "parent") else None
    return None


def _truncate_title(title: str, max_length: int = 40) -> str:
    """Truncate window title to max_length characters."""
    if not title:
        return "Untitled"
    if len(title) <= max_length:
        return title
    return title[: max_length - 1] + "…"


def _make_menu_widget(items: list) -> QWidget:
    """Build a plain QWidget vertical menu from a list of (label, callback) or _SEP."""
    w = QWidget()
    w.setObjectName("MenuWidget")
    layout = QVBoxLayout(w)
    layout.setContentsMargins(4, 4, 4, 4)
    layout.setSpacing(0)

    for item in items:
        if item is _SEP:
            sep = QWidget()
            sep.setFixedHeight(1)
            sep.setStyleSheet("background: rgba(255,255,255,40);")
            layout.addWidget(sep)
        else:
            label, cb, enabled = item
            btn = QPushButton(label)
            btn.setFlat(True)
            btn.setEnabled(enabled)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            btn.setStyleSheet(
                "QPushButton { color: white; text-align: left; padding: 6px 12px;"
                " background: transparent; border: none; }"
                "QPushButton:hover { background: rgba(255,255,255,30); }"
                "QPushButton:disabled { color: rgba(255,255,255,80); }"
            )
            if cb:
                btn.clicked.connect(cb)
            layout.addWidget(btn)

    w.setStyleSheet(
        "QWidget#MenuWidget { background: rgba(30,30,46,240);"
        " border-radius: 8px; border: 1px solid rgba(255,255,255,50); }"
    )
    w.adjustSize()
    return w


def _show_overlay_menu(items: list, anchor_global, parent_widget, dock_window=None):
    """Show items as an OverlayPopup above anchor_global."""
    from .overlay_popup import OverlayPopup

    screen = (
        parent_widget.screen()
        or __import__(
            "PyQt6.QtWidgets", fromlist=["QApplication"]
        ).QApplication.primaryScreen()
    )

    content = _make_menu_widget(items)
    popup = OverlayPopup(
        content, anchor_global, screen, placement="above", dock_window=dock_window
    )

    # Wire each button to also close the popup
    for btn in content.findChildren(QPushButton):
        btn.clicked.connect(popup.close)


# ------------------------------------------------------------------ #
#  Pin / unpin helpers
# ------------------------------------------------------------------ #


def _pin_app(icon_widget, app):
    dock_bar = _dock_bar_of(icon_widget)
    if dock_bar is None:
        logger.error("Pin: no DockBar found")
        return
    dock_bar.pin_app(app.desktop_path)
    logger.info(f"Pinned {app.desktop_path}")


def _unpin_app(icon_widget, app):
    dock_bar = _dock_bar_of(icon_widget)
    if dock_bar is None:
        logger.error("Unpin: no DockBar found")
        return
    dock_bar.unpin_app(app.desktop_path)
    logger.info(f"Unpinned {app.desktop_path}")


def _close_all_windows(icon_widget, app):
    if hasattr(icon_widget, "close_all_windows"):
        icon_widget.close_all_windows()
        return
    # Fallback for icon widgets without the helper
    from . import window_control

    for wid in app.window_ids:
        window_control.close_window(wid)


# ------------------------------------------------------------------ #
#  Properties dialog
# ------------------------------------------------------------------ #


def show_properties(app, parent=None):
    """Show an app properties dialog.

    Parent is intentionally set to None on Wayland to avoid inheriting the
    layer-shell window geometry (which would make the dialog fill the screen).
    """
    from PyQt6.QtCore import QSize
    from PyQt6.QtGui import QGuiApplication

    # On Wayland the dock window IS the layer-shell surface; using it as the
    # QDialog parent causes the compositor to size the dialog identically.
    # Pass None so the dialog is an independent top-level window.
    dlg_parent = None
    if QGuiApplication.platformName() != "wayland":
        dlg_parent = parent  # X11: native parenting is fine

    dlg = QDialog(dlg_parent)
    dlg.setWindowTitle(f"{app.name} — Properties")
    dlg.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.WindowCloseButtonHint)
    dlg.setFixedWidth(460)
    dlg.setStyleSheet(
        "QDialog { background-color: rgba(30,30,46,245); color: white; }"
        " QLabel { color: rgba(255,255,255,200); }"
    )

    layout = QFormLayout(dlg)
    layout.setContentsMargins(16, 16, 16, 16)
    layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

    from .icon_theme import get_icon

    icon_label = QLabel()
    icon = get_icon(app.icon_name, 48)
    icon_label.setPixmap(icon.pixmap(QSize(48, 48)))
    layout.addRow("Icon:", icon_label)

    layout.addRow("Name:", QLabel(app.name))
    layout.addRow("Desktop file:", QLabel(app.desktop_path))
    layout.addRow("Exec:", QLabel(app.exec_cmd or "—"))
    layout.addRow("Icon name:", QLabel(app.icon_name))
    layout.addRow("StartupWMClass:", QLabel(app.startup_wm_class or "—"))
    layout.addRow("Running:", QLabel("Yes" if app.is_running else "No"))
    layout.addRow("Windows:", QLabel(str(len(app.window_ids))))
    if app.actions:
        layout.addRow("Actions:", QLabel(", ".join(app.actions.keys())))

    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.rejected.connect(dlg.reject)
    buttons.button(QDialogButtonBox.StandardButton.Close).clicked.connect(dlg.accept)
    layout.addRow(buttons)

    dlg.adjustSize()
    dlg.exec()
    logger.debug(f"Showed properties for {app.name}")


def show_about(parent=None):
    """Show the About dialog.

    On Wayland+layer-shell every in-process top-level window is promoted to a
    full-screen layer surface, so the About dialog runs in a child process
    (via dialog_runner) where QT_WAYLAND_SHELL_INTEGRATION is unset and the
    window appears as a normal xdg-shell dialog.
    On X11 it is shown in-process with native window parenting.
    """
    from .layer_shell import layer_shell_active

    if layer_shell_active():
        from . import __version__
        from .dialog_runner import spawn_dialog

        spawn_dialog("about", [__version__])
        logger.info("About dialog spawned in child process")
        return

    from . import __version__

    QMessageBox.about(
        parent,
        "About linxdock",
        f"<b>linxdock</b> v{__version__}<br><br>"
        "A macOS-style dock panel for Linux.<br>"
        "PyQt6 · Wayland layer-shell / X11",
    )
    logger.info("About dialog shown")


# ------------------------------------------------------------------ #
#  Icon context menu
# ------------------------------------------------------------------ #


def create_icon_context_menu(icon_widget, parent) -> "QMenu | None":
    """Create context menu for app icon.

    On Wayland+layer-shell: shows an OverlayPopup and returns None.
    On X11: returns a QMenu for the caller to exec().
    """
    from .layer_shell import layer_shell_active

    app = icon_widget.app_entry

    def _pin():
        _pin_app(icon_widget, app)

    def _unpin():
        _unpin_app(icon_widget, app)

    def _close():
        _close_all_windows(icon_widget, app)

    def _props():
        # In layer-shell mode every in-process dialog becomes a fullscreen
        # layer surface, so show Properties in a clean child process.
        if layer_shell_active():
            from .dialog_runner import spawn_dialog

            spawn_dialog("properties", [app.desktop_path])
        else:
            show_properties(app, icon_widget.window() if icon_widget.parent() else None)

    window_count = len(app.window_ids)
    if window_count == 1:
        close_text = "Close Window"
    elif window_count > 1:
        close_text = f"Close All Windows ({window_count})"
    else:
        close_text = None

    if layer_shell_active():
        items = []
        if not app.is_running:
            items.append(("Launch", icon_widget.launch_app, True))
            items.append(_SEP)

        # Window selection (issue #5)
        if window_count > 1:
            from . import window_control

            for wid in app.window_ids:
                # Get window title from window_titles dict, fallback to "Untitled"
                title = app.window_titles.get(str(wid), "")
                display_title = _truncate_title(title, 40)
                logger.info(f"Window menu: adding '{display_title}' with ID {wid}")
                # Use lambda to ignore the 'checked' parameter from clicked signal
                items.append(
                    (
                        display_title,
                        lambda checked=False, window_id=wid: window_control.activate_window(
                            window_id
                        ),
                        True,
                    )
                )
            items.append(_SEP)

        # Desktop actions (issue #4)
        for action_name, exec_cmd in app.actions.items():
            items.append(
                (
                    action_name,
                    lambda checked=False, dp=app.desktop_path, an=action_name, cmd=exec_cmd: launch_action_cmd(
                        dp, an, cmd
                    ),
                    True,
                )
            )
        if app.actions:
            items.append(_SEP)

        if app.is_pinned:
            items.append(("Unpin from Dock", _unpin, True))
        else:
            items.append(("Pin to Dock", _pin, True))
        if close_text:
            items.append(_SEP)
            items.append((close_text, _close, True))
        items.append(_SEP)
        items.append(("Properties", _props, True))

        dock_window = icon_widget.window()
        anchor = dock_window.local_to_screen(
            icon_widget.mapTo(dock_window, icon_widget.rect().center())
        )
        _show_overlay_menu(items, anchor, icon_widget, dock_window=dock_window)
        logger.info("overlay popup: icon context menu")
        return None

    logger.info("native popup: icon context menu")
    menu = QMenu(parent)
    if not app.is_running:
        launch_action = menu.addAction(QIcon.fromTheme("system-run"), "Launch")
        launch_action.triggered.connect(icon_widget.launch_app)
        menu.addSeparator()

    # Window selection (issue #5)
    if window_count > 1:
        from . import window_control

        for wid in app.window_ids:
            # Get window title from window_titles dict, fallback to "Untitled"
            title = app.window_titles.get(str(wid), "")
            display_title = _truncate_title(title, 40)
            logger.info(f"Window menu (X11): adding '{display_title}' with ID {wid}")
            win_action = menu.addAction(display_title)
            # Lambda to capture window_id and ignore 'checked' parameter
            win_action.triggered.connect(
                lambda checked=False, window_id=wid: window_control.activate_window(
                    window_id
                )
            )
        menu.addSeparator()

    # Desktop actions (issue #4)
    for action_name, exec_cmd in app.actions.items():
        action = menu.addAction(action_name)
        action.triggered.connect(
            lambda checked, dp=app.desktop_path, an=action_name, cmd=exec_cmd: launch_action_cmd(
                dp, an, cmd
            )
        )
    if app.actions:
        menu.addSeparator()

    if app.is_pinned:
        pin_action = menu.addAction(QIcon.fromTheme("list-remove"), "Unpin from Dock")
        pin_action.triggered.connect(_unpin)
    else:
        pin_action = menu.addAction(QIcon.fromTheme("list-add"), "Pin to Dock")
        pin_action.triggered.connect(_pin)
    if close_text:
        menu.addSeparator()
        close_action = menu.addAction(QIcon.fromTheme("window-close"), close_text)
        close_action.triggered.connect(_close)
    menu.addSeparator()
    props_action = menu.addAction(QIcon.fromTheme("document-properties"), "Properties")
    props_action.triggered.connect(_props)
    return menu


# ------------------------------------------------------------------ #
#  Trash icon context menu
# ------------------------------------------------------------------ #


def create_trash_context_menu(trash_icon) -> "QMenu | None":
    """Create context menu for the trash icon.

    On Wayland+layer-shell: shows an OverlayPopup and returns None.
    On X11: returns a QMenu for the caller to exec().
    """
    from .layer_shell import layer_shell_active

    is_empty = trash_icon.is_trash_empty()

    def _open():
        trash_icon.open_trash()

    def _empty():
        trash_icon.empty_trash()

    if layer_shell_active():
        items = [
            ("Open in Files", _open, True),
            _SEP,
            ("Empty Trash", _empty, not is_empty),
        ]
        dock_window = trash_icon.window()
        anchor = dock_window.local_to_screen(
            trash_icon.mapTo(dock_window, trash_icon.rect().center())
        )
        _show_overlay_menu(items, anchor, trash_icon, dock_window=dock_window)
        logger.info("overlay popup: trash context menu")
        return None

    logger.info("native popup: trash context menu")
    menu = QMenu(trash_icon)
    open_action = menu.addAction(
        QIcon.fromTheme("system-file-manager"), "Open in Files"
    )
    open_action.triggered.connect(_open)
    menu.addSeparator()
    empty_action = menu.addAction(QIcon.fromTheme("edit-delete"), "Empty Trash")
    empty_action.setEnabled(not is_empty)
    empty_action.triggered.connect(_empty)
    return menu


# ------------------------------------------------------------------ #
#  Dock (empty area) context menu
# ------------------------------------------------------------------ #


def _add_application(parent):
    from .app_chooser import choose_application
    from .dock_bar import SEPARATOR_TOKEN

    dock_bar = _dock_bar_of(parent)
    if dock_bar is None:
        return
    exclude = {p for p in dock_bar.config.pinned_apps if p != SEPARATOR_TOKEN}
    for children in dock_bar.config.pinned_folders.values():
        exclude.update(children)

    from .layer_shell import layer_shell_active

    if layer_shell_active():
        # Wayland+layer-shell: in-process dialogs would open fullscreen.
        import json

        from .dialog_runner import spawn_dialog

        def _pin_result(path):
            if path:
                dock_bar.pin_app(path)
                logger.info(f"Added application via dialog: {path}")

        spawn_dialog("appchooser", [json.dumps(sorted(exclude))], on_result=_pin_result)
        return

    path = choose_application(parent.window() if parent.parent() else None, exclude)
    if path:
        dock_bar.pin_app(path)
        logger.info(f"Added application via dialog: {path}")


def _add_folder(parent):
    from .app_chooser import ask_home_folder

    dock_bar = _dock_bar_of(parent)
    if dock_bar is None:
        return

    from .layer_shell import layer_shell_active

    if layer_shell_active():
        import json

        from .dialog_runner import spawn_dialog

        def _folder_result(path):
            if path:
                dock_bar.add_home_folder(path)
                logger.info(f"Added home folder via dialog: {path}")

        spawn_dialog(
            "homefolder",
            [json.dumps(list(dock_bar.config.pinned_home_folders))],
            on_result=_folder_result,
        )
        return

    path = ask_home_folder(
        parent.window() if parent.parent() else None,
        existing=list(dock_bar.config.pinned_home_folders),
    )
    if path:
        dock_bar.add_home_folder(path)
        logger.info(f"Added home folder via dialog: {path}")


def _add_separator(parent):
    dock_bar = _dock_bar_of(parent)
    if dock_bar is None:
        return
    dock_bar.add_separator()
    logger.info("Added separator")


def create_dock_context_menu(dock_bar, parent, click_pos=None) -> "QMenu | None":
    """Create context menu for empty dock area.

    On Wayland+layer-shell: shows an OverlayPopup and returns None.
    On X11: returns a QMenu.

    Args:
        dock_bar: The DockBar widget.
        parent: The parent widget (usually also the DockBar).
        click_pos: Global QPoint of the right-click. When given, the menu
                   anchors at that position instead of the widget centre.
    """
    from .layer_shell import layer_shell_active

    def _prefs():
        from PyQt6.QtCore import QProcess

        QProcess.startDetached("linxdock-preferences", [])

    def _add_app():
        _add_application(parent)

    def _add_fld():
        _add_folder(parent)

    def _add_sep():
        _add_separator(parent)

    if layer_shell_active():
        items = [
            ("Add Application...", _add_app, True),
            ("Add Folder...", _add_fld, True),
            _SEP,
            ("Preferences", _prefs, True),
            _SEP,
            (
                "About linxdock",
                lambda: show_about(parent.window() if parent.parent() else None),
                True,
            ),
        ]
        dock_window = parent.window()
        if click_pos is not None:
            anchor = click_pos
        else:
            anchor = dock_window.local_to_screen(
                parent.mapTo(dock_window, parent.rect().center())
            )
        _show_overlay_menu(items, anchor, parent, dock_window=dock_window)
        logger.info("overlay popup: dock context menu")
        return None

    logger.info("native popup: dock context menu")
    menu = QMenu(parent)
    add_app_action = menu.addAction(QIcon.fromTheme("list-add"), "Add Application...")
    add_app_action.triggered.connect(_add_app)
    add_folder_action = menu.addAction(QIcon.fromTheme("folder-new"), "Add Folder...")
    add_folder_action.triggered.connect(_add_fld)
    menu.addSeparator()
    prefs_action = menu.addAction(QIcon.fromTheme("preferences-system"), "Preferences")
    prefs_action.triggered.connect(_prefs)
    menu.addSeparator()
    about_action = menu.addAction(QIcon.fromTheme("help-about"), "About linxdock")
    about_action.triggered.connect(
        lambda: show_about(parent.window() if parent.parent() else None)
    )
    return menu


def open_preferences_dialog(dock_bar, parent):
    """Open preferences dialog (singleton — an existing dialog is raised).

    On Wayland+layer-shell the dialog runs in a child process (see
    dialog_runner) and the dock applies the config it saves via the
    QFileSystemWatcher installed by DockWindow.
    """
    from .layer_shell import layer_shell_active

    if layer_shell_active():
        from .dialog_runner import spawn_dialog

        proc = getattr(open_preferences_dialog, "_proc", None)
        if proc is not None:
            logger.info("Preferences dialog already open (child process)")
            return
        proc = spawn_dialog("preferences")
        open_preferences_dialog._proc = proc

        def _done(_code):
            open_preferences_dialog._proc = None

        if proc is not None:
            proc.finished.connect(_done)
        return

    from .preferences import PreferencesDialog

    if getattr(open_preferences_dialog, "_dialog", None) is not None:
        dlg = open_preferences_dialog._dialog
        dlg.raise_()
        dlg.activateWindow()
        return
    dlg = PreferencesDialog(dock_bar.config, None)
    open_preferences_dialog._dialog = dlg

    def on_config_changed(new_config):
        dock_window = parent.window()
        # Update the window's config first so position_dock() (called inside
        # apply_config) reads the correct panel/icon sizes.
        if hasattr(dock_window, "config"):
            dock_window.config = new_config
        dock_bar.apply_config(new_config)
        if hasattr(dock_window, "position_dock"):
            dock_window.position_dock()
        logger.info(f"Config applied: icon_size={new_config.icon_size}")

    dlg.config_changed.connect(on_config_changed)
    dlg.finished.connect(lambda _: setattr(open_preferences_dialog, "_dialog", None))
    dlg.show()
    dlg.raise_()
    dlg.activateWindow()


def launch_action_cmd(desktop_path: str, action_name: str, action_exec: str):
    """Launch a desktop action (e.g., 'New Window') using GIO.

    Args:
        desktop_path: Path to .desktop file
        action_name: Name of the action
        action_exec: Exec command for the action
    """
    from .desktop_entry import launch_desktop_file

    logger.info(f"Launching action '{action_name}' for {desktop_path}")

    import tempfile
    from pathlib import Path

    with tempfile.NamedTemporaryFile(mode="w", suffix=".desktop", delete=False) as f:
        with open(desktop_path, "r") as orig:
            content = orig.read()

        lines = content.split("\n")
        entry_lines = []
        in_entry = False
        for line in lines:
            if line.strip() == "[Desktop Entry]":
                in_entry = True
            elif line.strip().startswith("["):
                in_entry = False

            if in_entry and line.startswith("Exec="):
                entry_lines.append(f"Exec={action_exec}")
            elif in_entry:
                entry_lines.append(line)

        f.write("\n".join(entry_lines))
        temp_path = f.name

    try:
        success = launch_desktop_file(temp_path)
        if not success:
            logger.error(f"Failed to launch action '{action_name}'")
    finally:
        Path(temp_path).unlink(missing_ok=True)
