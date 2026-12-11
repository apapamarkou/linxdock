"""Desktop entry parsing using XDG standards."""

import logging
import os
import shlex
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from xdg import BaseDirectory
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
            action_display_name = entry.get(
                "Name", group=f"Desktop Action {action_name}"
            )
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


def _should_wrap_in_systemd_scope() -> bool:
    """True when running under systemd and systemd-run is available."""
    if not (os.environ.get("INVOCATION_ID") or os.environ.get("SYSTEMD_EXEC_PID")):
        return False
    return shutil.which("systemd-run") is not None


def _child_setup_setsid() -> None:
    """Run in the forked child: detach into a new session."""
    try:
        os.setsid()
    except OSError:
        pass


def launch_desktop_file(desktop_path: str, files: list[str] | None = None) -> bool:
    """Launch a .desktop file using GIO, which handles all field codes correctly.

    Args:
        desktop_path: Path to .desktop file
        files: Optional list of file paths or URLs to pass to application

    Returns:
        True if launch succeeded, False otherwise
    """
    try:
        from gi.repository import Gio, GLib
    except ImportError:
        logger.error(
            "PyGObject not available, cannot launch with proper field code handling"
        )
        return False

    try:
        desktop_file = Gio.DesktopAppInfo.new_from_filename(desktop_path)
        if desktop_file is None:
            logger.error(f"Failed to load desktop file: {desktop_path}")
            return False

        gfiles = []
        if files:
            for file_path in files:
                if file_path.startswith(("http://", "https://", "ftp://")):
                    gfiles.append(Gio.File.new_for_uri(file_path))
                else:
                    gfiles.append(Gio.File.new_for_path(file_path))

        context = Gio.AppLaunchContext.new()
        app = desktop_file
        wrapped_app = False
        if (
            _should_wrap_in_systemd_scope()
            and not desktop_file.get_boolean("Terminal")
            and not desktop_file.get_string("Path")
        ):
            cmdline = desktop_file.get_commandline()
            if cmdline:
                wrapped = Gio.AppInfo.create_from_commandline(
                    "systemd-run --user --scope --collect -- " + cmdline,
                    desktop_file.get_name(),
                    (
                        Gio.AppInfoCreateFlags.SUPPORTS_URIS
                        if gfiles
                        else Gio.AppInfoCreateFlags.NONE
                    ),
                )
                if wrapped is not None:
                    app = wrapped
                    wrapped_app = True

        uris = [f.get_uri() for f in gfiles]
        if not wrapped_app:
            success = app.launch_uris_as_manager(
                uris,
                context,
                GLib.SpawnFlags.SEARCH_PATH,
                _child_setup_setsid,
                None,
            )
        else:
            success = app.launch(gfiles, context)

        if success:
            logger.info(f"Launched {desktop_path}")
        else:
            logger.error(f"Failed to launch {desktop_path}")

        return success

    except GLib.Error as e:
        logger.error(f"GIO launch error for {desktop_path}: {e}")
        return False
    except (OSError, ImportError) as e:
        logger.error(f"Unexpected error launching {desktop_path}: {e}")
        return False


def expand_field_codes(
    exec_str: str,
    desktop_path: str,
    app_name: str,
    icon_name: str,
    files: list[str] | None = None,
) -> list[str]:
    """Expand Desktop Entry field codes according to freedesktop.org spec.

    Args:
        exec_str: The Exec= value from .desktop file
        desktop_path: Path to the .desktop file (for %k)
        app_name: Translated application name (for %c)
        icon_name: Icon name (for %i)
        files: List of file paths or URLs to pass

    Returns:
        List of command arguments ready for subprocess
    """
    import re

    # Handle %% -> literal % (use placeholder to avoid double-processing)
    exec_str = exec_str.replace("%%", "\x00")

    files = files or []

    # %f - single file path (first file only)
    if "%f" in exec_str:
        file_arg = files[0] if files else ""
        exec_str = exec_str.replace("%f", file_arg)

    # %F - list of files (space-separated)
    if "%F" in exec_str:
        files_arg = " ".join(shlex.quote(f) for f in files) if files else ""
        exec_str = exec_str.replace("%F", files_arg)

    # %u - single URL (first entry)
    if "%u" in exec_str:
        url_arg = files[0] if files else ""
        exec_str = exec_str.replace("%u", url_arg)

    # %U - list of URLs (space-separated)
    if "%U" in exec_str:
        urls_arg = " ".join(shlex.quote(f) for f in files) if files else ""
        exec_str = exec_str.replace("%U", urls_arg)

    # %i - "--icon <icon_name>" or empty string
    if "%i" in exec_str:
        icon_arg = f"--icon {shlex.quote(icon_name)}" if icon_name else ""
        exec_str = exec_str.replace("%i", icon_arg)

    # %c - translated application name
    if "%c" in exec_str:
        exec_str = exec_str.replace("%c", app_name)

    # %k - desktop file location
    if "%k" in exec_str:
        exec_str = exec_str.replace("%k", desktop_path)

    # Remove deprecated field codes (%d, %D, %n, %N, %v)
    for code in ["%d", "%D", "%n", "%N", "%v"]:
        exec_str = exec_str.replace(code, "")

    # Restore literal %
    exec_str = exec_str.replace("\x00", "%")

    # Strip extra whitespace from removed codes
    exec_str = re.sub(r" +", " ", exec_str).strip()

    return shlex.split(exec_str)


def launch_desktop_file_manual(
    desktop_path: str, files: list[str] | None = None
) -> bool:
    """Launch a .desktop file without GIO, using manual field-code expansion.

    Fallback for when PyGObject/GIO is unavailable.  Parses Exec=, Terminal=,
    and Path= directly from the desktop file, expands field codes via
    expand_field_codes(), and launches the result with subprocess.Popen.

    Args:
        desktop_path: Path to the .desktop file.
        files: Optional list of file paths or URLs to pass to the application.

    Returns:
        True if the process was started successfully, False otherwise.
    """
    try:
        exec_str = ""
        terminal = False
        working_dir: str | None = None
        app_name = ""
        icon_name = ""

        with open(desktop_path, encoding="utf-8", errors="replace") as fh:
            in_desktop_entry = False
            for line in fh:
                line = line.rstrip("\n")
                if line.startswith("["):
                    in_desktop_entry = line.strip() == "[Desktop Entry]"
                    continue
                if not in_desktop_entry:
                    continue
                if "=" not in line or line.startswith("#"):
                    continue
                key, _, value = line.partition("=")
                key = key.strip()
                value = value.strip()
                if key == "Exec":
                    exec_str = value
                elif key == "Terminal":
                    terminal = value.lower() in ("true", "1", "yes")
                elif key == "Path":
                    working_dir = value if value else None
                elif key == "Name":
                    # Only capture unlocalized Name= (no [xx] locale suffix)
                    if not app_name:
                        app_name = value
                elif key == "Icon" and not icon_name:
                    icon_name = value

        if not exec_str:
            logger.error(f"No Exec= found in {desktop_path}")
            return False

        args = expand_field_codes(exec_str, desktop_path, app_name, icon_name, files)

        if terminal:
            import shutil

            terminal_cmd: list[str] = []
            for term in (
                "konsole",
                "gnome-terminal",
                "xterm",
                "xfce4-terminal",
                "alacritty",
            ):
                if shutil.which(term):
                    if term == "gnome-terminal":
                        terminal_cmd = [term, "--"]
                    else:
                        terminal_cmd = [term, "-e"]
                    break
            if not terminal_cmd:
                logger.error("No terminal emulator found for Terminal=true application")
                return False
            args = terminal_cmd + args

        subprocess.Popen(
            args,
            cwd=working_dir,
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        logger.info(f"Launched via manual fallback: {args[0]}")
        return True

    except FileNotFoundError:
        logger.error(f"Desktop file not found: {desktop_path}")
        return False
    except (OSError, subprocess.SubprocessError) as e:
        logger.error(f"Manual launch failed for {desktop_path}: {e}")
        return False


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
        # Scan directories in XDG precedence order: system first, user last.
        # We iterate in that order and use direct assignment so that later
        # (higher-priority) entries overwrite earlier ones.  User files in
        # ~/.local/share/applications therefore always win over system files
        # for the same key.

        # Build directory list from XDG data dirs
        dirs = []
        for data_dir in BaseDirectory.xdg_data_dirs:
            app_dir = str(Path(data_dir) / "applications")
            if app_dir not in dirs:
                dirs.append(app_dir)

        # Add flatpak directories
        for flatpak_dir in _FLATPAK_DIRS:
            if flatpak_dir not in dirs:
                dirs.append(flatpak_dir)

        # Collect all paths while preserving per-directory order; deduplicate
        # across directories (a file that appears in two dirs is kept once,
        # from the first dir it appears in — dedup doesn't affect the
        # overwrite logic below because we write by content key, not path).
        scanned: list[str] = []
        for d in dirs:
            dpath = Path(d)
            if dpath.exists():
                scanned.extend(str(p) for p in dpath.glob("*.desktop"))
        paths = list(dict.fromkeys(scanned))

        # Record mtimes of watched dirs
        self._mtimes = {}
        for d in dirs:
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

                # Skip entries that are pure URL/MIME handlers with no
                # StartupWMClass: they own no windows and should not steal
                # exec-basename or name keys from the real app desktop file.
                # Detection: NoDisplay=true combined with a URL-only Exec
                # (%u / %U placeholder but no %f/%F), or the stem ends with
                # "-url-handler".  Such files may still match by exact
                # basename (step 1/2 in match()), but won't claim shared keys.
                swc = entry.get("StartupWMClass", "")
                no_display = entry.get("NoDisplay", "").lower() == "true"
                exec_val = entry.getExec() or ""
                is_url_handler = Path(path).stem.lower().endswith("-url-handler") or (
                    no_display
                    and bool(exec_val)
                    and ("%u" in exec_val.lower() or "%U" in exec_val)
                    and "%f" not in exec_val.lower()
                    and "%F" not in exec_val
                )

                stem = Path(path).stem.lower()
                # Direct assignment: later (user) files overwrite earlier
                # (system) files for the same key.
                self.by_basename[stem] = path

                if swc:
                    self.by_startup_wm_class[swc.lower()] = path

                # URL-handler entries are excluded from exec-basename and name
                # lookups so they don't shadow the real app desktop file.
                if not is_url_handler:
                    if exec_val:
                        try:
                            first_token = shlex.split(exec_val)[0]
                            eb = os.path.basename(first_token).lower()
                            self.by_exec_basename[eb] = path
                        except ValueError:
                            pass

                    name = entry.getName() or ""
                    if name:
                        self.by_name[name.lower()] = path
            except (ValueError, KeyError, OSError):
                pass

        logger.debug(f"DesktopIndex built: {len(self.by_basename)} entries")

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
        d = d.removesuffix(".desktop")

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

        logger.debug(
            f"DesktopIndex: no match for desktop={desktop!r} cls={cls!r} name={resource_name!r}"
        )
        return None
