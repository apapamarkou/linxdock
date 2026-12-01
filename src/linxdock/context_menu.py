"""Context menu creation."""

import logging
import os
import shlex
import subprocess
from subprocess import SubprocessError

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QMenu, QPushButton, QSizePolicy, QVBoxLayout, QWidget

logger = logging.getLogger(__name__)

# Separator sentinel
_SEP = object()


def _clean_env() -> dict:
    """Return os.environ copy without layer-shell vars so child processes are unaffected."""
    env = os.environ.copy()
    env.pop("QT_WAYLAND_SHELL_INTEGRATION", None)
    return env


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
    screen = parent_widget.screen() or __import__(
        "PyQt6.QtWidgets", fromlist=["QApplication"]
    ).QApplication.primaryScreen()

    content = _make_menu_widget(items)
    popup = OverlayPopup(content, anchor_global, screen, placement="above",
                         dock_window=dock_window)

    # Wire each button to also close the popup
    for btn in content.findChildren(QPushButton):
        btn.clicked.connect(popup.close)


def create_icon_context_menu(icon_widget, parent) -> "QMenu | None":
    """Create context menu for app icon.

    On Wayland+layer-shell: shows an OverlayPopup and returns None.
    On X11: returns a QMenu for the caller to exec().
    """
    from .layer_shell import layer_shell_active
    app = icon_widget.app_entry

    if layer_shell_active():
        items = []
        if not app.is_running:
            items.append(("Launch", icon_widget.launch_app, True))
            items.append(_SEP)
        for action_name, exec_cmd in app.actions.items():
            items.append((action_name, lambda checked=False, cmd=exec_cmd: launch_action_cmd(cmd), True))
        if app.actions:
            items.append(_SEP)
        if app.is_pinned:
            items.append(("Unpin from Dock", lambda: logger.info(f"TODO: Unpin {app.desktop_path}"), True))
        else:
            items.append(("Pin to Dock", lambda: logger.info(f"TODO: Pin {app.desktop_path}"), True))
        items.append(_SEP)
        items.append(("Properties", lambda: show_properties(app), True))

        dock_window = icon_widget.window()
        anchor = dock_window.local_to_screen(icon_widget.mapTo(dock_window, icon_widget.rect().center()))
        _show_overlay_menu(items, anchor, icon_widget, dock_window=dock_window)
        logger.info("overlay popup: icon context menu")
        return None

    # X11 / native path
    logger.info("native popup: icon context menu")
    menu = QMenu(parent)
    if not app.is_running:
        launch_action = menu.addAction(QIcon.fromTheme("system-run"), "Launch")
        launch_action.triggered.connect(icon_widget.launch_app)
        menu.addSeparator()
    for action_name, exec_cmd in app.actions.items():
        action = menu.addAction(action_name)
        action.triggered.connect(lambda checked, cmd=exec_cmd: launch_action_cmd(cmd))
    if app.actions:
        menu.addSeparator()
    if app.is_pinned:
        pin_action = menu.addAction(QIcon.fromTheme("list-remove"), "Unpin from Dock")
        pin_action.triggered.connect(lambda: logger.info(f"TODO: Unpin {app.desktop_path}"))
    else:
        pin_action = menu.addAction(QIcon.fromTheme("list-add"), "Pin to Dock")
        pin_action.triggered.connect(lambda: logger.info(f"TODO: Pin {app.desktop_path}"))
    menu.addSeparator()
    props_action = menu.addAction(QIcon.fromTheme("document-properties"), "Properties")
    props_action.triggered.connect(lambda: show_properties(app))
    return menu


def create_dock_context_menu(dock_bar, parent) -> "QMenu | None":
    """Create context menu for empty dock area.

    On Wayland+layer-shell: shows an OverlayPopup and returns None.
    On X11: returns a QMenu.
    """
    from .layer_shell import layer_shell_active

    if layer_shell_active():
        items = [
            ("Add Application...", lambda: logger.info("TODO: Add application dialog"), True),
            _SEP,
            ("Preferences", lambda: open_preferences_dialog(dock_bar, parent), True),
            _SEP,
            ("About linxdock", lambda: logger.info("linxdock v0.1.0"), True),
        ]
        dock_window = parent.window()
        anchor = dock_window.local_to_screen(parent.mapTo(dock_window, parent.rect().center()))
        _show_overlay_menu(items, anchor, parent, dock_window=dock_window)
        logger.info("overlay popup: dock context menu")
        return None

    logger.info("native popup: dock context menu")
    menu = QMenu(parent)
    add_app_action = menu.addAction(QIcon.fromTheme("list-add"), "Add Application...")
    add_app_action.triggered.connect(lambda: logger.info("TODO: Add application dialog"))
    menu.addSeparator()
    prefs_action = menu.addAction(QIcon.fromTheme("preferences-system"), "Preferences")
    prefs_action.triggered.connect(lambda: open_preferences_dialog(dock_bar, parent))
    menu.addSeparator()
    about_action = menu.addAction(QIcon.fromTheme("help-about"), "About linxdock")
    about_action.triggered.connect(lambda: logger.info("linxdock v0.1.0"))
    return menu


def open_preferences_dialog(dock_bar, parent):
    """Open preferences dialog."""
    from .preferences import PreferencesDialog
    dialog = PreferencesDialog(dock_bar.config, None)

    def on_config_changed(new_config):
        dock_bar.config = new_config
        dock_window = parent.window()
        if hasattr(dock_window, "config"):
            dock_window.config = new_config
        if hasattr(dock_window, "position_dock"):
            dock_window.position_dock()
        logger.info(f"Config applied: icon_size={new_config.icon_size}")

    dialog.config_changed.connect(on_config_changed)
    dialog.exec()


def launch_action_cmd(cmd: str):
    """Launch desktop action command (child never inherits layer-shell env vars)."""
    try:
        for field_code in [" %f", " %F", " %u", " %U", " %i", " %c", " %k"]:
            cmd = cmd.replace(field_code, "")
        subprocess.Popen(shlex.split(cmd), env=_clean_env())
        logger.info(f"Launched action: {cmd}")
    except (SubprocessError, OSError) as e:
        logger.error(f"Failed to launch action: {e}")


def show_properties(app):
    """Show app properties (placeholder)."""
    logger.info(f"Properties for {app.name}:")
    logger.info(f"  Desktop file: {app.desktop_path}")
    logger.info(f"  Exec: {app.exec_cmd}")
    logger.info(f"  Icon: {app.icon_name}")
