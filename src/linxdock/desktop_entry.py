"""Desktop entry parsing using XDG standards."""

import logging
from dataclasses import dataclass, field
from pathlib import Path

from xdg.DesktopEntry import DesktopEntry
from xdg.Exceptions import ParsingError

logger = logging.getLogger(__name__)


@dataclass
class AppEntry:
    """Represents a desktop application."""

    desktop_path: str
    name: str
    icon_name: str
    icon_path: str | None
    exec_cmd: str
    actions: dict[str, str] = field(default_factory=dict)
    is_pinned: bool = False
    is_running: bool = False
    window_ids: list[int] = field(default_factory=list)
    badge_count: int = 0
    progress: float = -1.0
    is_folder: bool = False
    folder_children: list[str] = field(default_factory=list)
    startup_wm_class: str | None = None


def parse_desktop_file(path: str) -> AppEntry | None:
    """Parse a .desktop file and return AppEntry.

    Args:
        path: Absolute path to .desktop file

    Returns:
        AppEntry if successful, None if parsing failed
    """
    if not Path(path).exists():
        logger.warning(f"Desktop file not found: {path}")
        return None

    try:
        entry = DesktopEntry(path)

        # Get basic fields
        name = entry.getName() or Path(path).stem
        icon = entry.getIcon() or "application-x-executable"
        exec_cmd = entry.getExec() or ""

        # Get actions (e.g., "New Window", "New Private Window")
        actions = {}
        action_list = entry.get("Actions", list=True) or []
        for action_name in action_list:
            action_exec = entry.get(f"Desktop Action {action_name}", "Exec")
            if action_exec:
                actions[action_name] = action_exec

        # Get StartupWMClass hint
        startup_wm_class = entry.get("StartupWMClass")

        app_entry = AppEntry(
            desktop_path=path,
            name=name,
            icon_name=icon,
            icon_path=icon if icon.startswith("/") else None,
            exec_cmd=exec_cmd,
            actions=actions,
            startup_wm_class=startup_wm_class,
        )

        logger.debug(f"Parsed {path}: name={name}, icon={icon}")
        return app_entry

    except ParsingError as e:
        logger.error(f"Failed to parse {path}: {e}")
        return None


def find_desktop_files(search_dirs: list[str] | None = None) -> list[str]:
    """Find all .desktop files in standard directories.

    Args:
        search_dirs: Optional list of directories to search

    Returns:
        List of absolute paths to .desktop files
    """
    if search_dirs is None:
        search_dirs = [
            "/usr/share/applications",
            "/usr/local/share/applications",
            str(Path.home() / ".local/share/applications"),
        ]

    desktop_files = []
    for directory in search_dirs:
        dir_path = Path(directory)
        if dir_path.exists():
            desktop_files.extend(str(p) for p in dir_path.glob("*.desktop"))

    logger.info(f"Found {len(desktop_files)} .desktop files")
    return desktop_files
