"""Context menu creation."""

import logging
import shlex
import subprocess
from subprocess import SubprocessError

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QMenu

logger = logging.getLogger(__name__)


def create_icon_context_menu(icon_widget, parent) -> QMenu:
    """Create context menu for app icon.

    Args:
        icon_widget: AppIcon instance
        parent: Parent widget for menu

    Returns:
        QMenu instance
    """
    menu = QMenu(parent)
    app = icon_widget.app_entry

    # Launch (if not running)
    if not app.is_running:
        launch_action = menu.addAction(QIcon.fromTheme("system-run"), "Launch")
        launch_action.triggered.connect(icon_widget.launch_app)
        menu.addSeparator()

    # Desktop Actions
    for action_name, exec_cmd in app.actions.items():
        action = menu.addAction(action_name)
        action.triggered.connect(lambda checked, cmd=exec_cmd: launch_action_cmd(cmd))

    if app.actions:
        menu.addSeparator()

    # Pin/Unpin
    if app.is_pinned:
        pin_action = menu.addAction(QIcon.fromTheme("list-remove"), "Unpin from Dock")
        pin_action.triggered.connect(
            lambda: logger.info(f"TODO: Unpin {app.desktop_path}")
        )
    else:
        pin_action = menu.addAction(QIcon.fromTheme("list-add"), "Pin to Dock")
        pin_action.triggered.connect(
            lambda: logger.info(f"TODO: Pin {app.desktop_path}")
        )

    # Properties
    menu.addSeparator()
    props_action = menu.addAction(QIcon.fromTheme("document-properties"), "Properties")
    props_action.triggered.connect(lambda: show_properties(app))

    return menu


def create_dock_context_menu(dock_bar, parent) -> QMenu:
    """Create context menu for empty dock area.

    Args:
        dock_bar: DockBar instance
        parent: Parent widget for menu

    Returns:
        QMenu instance
    """
    menu = QMenu(parent)

    add_app_action = menu.addAction(QIcon.fromTheme("list-add"), "Add Application...")
    add_app_action.triggered.connect(
        lambda: logger.info("TODO: Add application dialog")
    )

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

    dialog = PreferencesDialog(dock_bar.config, parent)
    dialog.config_changed.connect(lambda new_config: logger.info(f"Config changed: {new_config.icon_size}"))
    dialog.exec()


def launch_action_cmd(cmd: str):
    """Launch desktop action command."""
    try:
        # Remove field codes
        for field_code in [" %f", " %F", " %u", " %U", " %i", " %c", " %k"]:
            cmd = cmd.replace(field_code, "")
        subprocess.Popen(shlex.split(cmd))
        logger.info(f"Launched action: {cmd}")
    except (SubprocessError, OSError) as e:
        logger.error(f"Failed to launch action: {e}")


def show_properties(app):
    """Show app properties dialog (placeholder)."""
    logger.info(f"Properties for {app.name}:")
    logger.info(f"  Desktop file: {app.desktop_path}")
    logger.info(f"  Exec: {app.exec_cmd}")
    logger.info(f"  Icon: {app.icon_name}")
