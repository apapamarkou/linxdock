"""Desktop entry parsing using XDG standards."""

import logging
import os
import shlex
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
    window_titles: dict[str, str] = field(default_factory=dict)  # window_id -> title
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
            # Get the action name and exec from the Desktop Action group
            action_display_name = entry.get("Name", group=f"Desktop Action {action_name}")
            action_exec = entry.get("Exec", group=f"Desktop Action {action_name}")
            if action_exec:
                # Use the display name if available, otherwise use the action key
                display_name = action_display_name or action_name
                actions[display_name] = action_exec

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
    """Find all .desktop files in standard directories."""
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


_FLATPAK_DIRS = [
    "/var/lib/flatpak/exports/share/applications",
    str(Path.home() / ".local/share/flatpak/exports/share/applications"),
]


class DesktopIndex:
    """Index of .desktop files for fast window→app matching.

    Built once; rebuilt automatically if any watched directory mtime changes.
    """

    def __init__(self):
        self._dirs: list[Path] = []
        self._mtimes: dict[str, float] = {}
        self.by_basename: dict[str, str] = {}
        self.by_startup_wm_class: dict[str, str] = {}
        self.by_exec_basename: dict[str, str] = {}
        self.by_name: dict[str, str] = {}
        self._build()

    # ------------------------------------------------------------------ #

    def _build(self):
        # Scan each directory once, then add flatpak dirs (deduplicated)
        scanned: list[str] = []
        dirs = [
            "/usr/share/applications",
            "/usr/local/share/applications",
            str(Path.home() / ".local/share/applications"),
        ] + _FLATPAK_DIRS
        for d in dirs:
            dpath = Path(d)
            if dpath.exists():
                scanned.extend(str(p) for p in dpath.glob("*.desktop"))
        paths = list(dict.fromkeys(scanned))

        # Record mtimes of watched dirs
        watched = dirs
        self._mtimes = {}
        for d in watched:
            try:
                self._mtimes[d] = Path(d).stat().st_mtime
            except OSError:
                pass

        self.by_basename = {}
        self.by_startup_wm_class = {}
        self.by_exec_basename = {}
        self.by_name = {}

        for path in paths:
            try:
                entry = DesktopEntry(path)
                if entry.get("Type") != "Application":
                    continue
                stem = Path(path).stem.lower()
                self.by_basename.setdefault(stem, path)

                swc = entry.get("StartupWMClass", "")
                if swc:
                    self.by_startup_wm_class.setdefault(swc.lower(), path)

                exec_val = entry.getExec() or ""
                if exec_val:
                    try:
                        first_token = shlex.split(exec_val)[0]
                        eb = os.path.basename(first_token).lower()
                        self.by_exec_basename.setdefault(eb, path)
                    except ValueError:
                        pass

                name = entry.getName() or ""
                if name:
                    self.by_name.setdefault(name.lower(), path)
            except Exception:
                pass

        logger.debug(
            f"DesktopIndex built: {len(self.by_basename)} entries"
        )

    def _stale(self) -> bool:
        for d, mt in self._mtimes.items():
            try:
                if Path(d).stat().st_mtime != mt:
                    return True
            except OSError:
                pass
        return False

    def _maybe_rebuild(self):
        if self._stale():
            logger.debug("DesktopIndex: rebuilding (dir mtime changed)")
            self._build()

    def match(self, desktop: str, cls: str, resource_name: str) -> str | None:
        """Return .desktop path for a window, or None if no match."""
        self._maybe_rebuild()
        d = desktop.lower() if desktop else ""
        c = cls.lower() if cls else ""
        r = resource_name.lower() if resource_name else ""
        # KWin's desktopFileName may come with or without the .desktop suffix
        if d.endswith(".desktop"):
            d = d[: -len(".desktop")]

        for key, index in [
            (d, self.by_basename),
            (c, self.by_basename),
            (c, self.by_startup_wm_class),
            (r, self.by_startup_wm_class),
            (c, self.by_exec_basename),
            (r, self.by_exec_basename),
            (c, self.by_name),
        ]:
            if key and key in index:
                return index[key]

        logger.debug(f"DesktopIndex: no match for desktop={desktop!r} cls={cls!r} name={resource_name!r}")
        return None
