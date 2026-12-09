"""Out-of-process dialog runner.

The dock process sets QT_WAYLAND_SHELL_INTEGRATION=layer-shell, which turns
*every* Qt top-level window (including dialogs) into a full-anchored layer
surface — i.e. a fullscreen window that blocks the desktop. Complex dialogs
(Preferences, with its nested native color picker) cannot be shown in-process
on Wayland+layer-shell, so they run in this child process with a clean
environment where they are ordinary xdg-shell windows.

Usage:
    python -m <pkg>.dialog_runner <dialog> [args...]

Dialogs:
    properties <desktop_path>          (no result)
    appchooser <exclude-json>          → chosen .desktop path or null
    foldername <existing-json>          → folder name or null
    preferences                         (saves config; dock reloads via watcher)

The final stdout line is a JSON object: {"result": ...} (or {"result": null}).
"""

import json
import logging
import sys

logger = logging.getLogger(__name__)


def _emit(result):
    print(json.dumps({"result": result}), flush=True)


def run_properties(desktop_path: str) -> None:
    from .context_menu import show_properties
    from .desktop_entry import parse_desktop_file

    app = parse_desktop_file(desktop_path)
    if app is None:
        logger.error(f"properties: cannot parse {desktop_path}")
        return
    show_properties(app, None)


def run_appchooser(exclude: list[str]) -> None:
    from .app_chooser import choose_application

    _emit(choose_application(None, exclude=set(exclude)))


def run_foldername(existing: list[str]) -> None:
    from .app_chooser import ask_folder_name

    _emit(ask_folder_name(None, existing=existing))


def run_homefolder(existing: list[str]) -> None:
    from .app_chooser import ask_home_folder

    _emit(ask_home_folder(None, existing=existing))


def run_about(version: str) -> None:
    """Show the About dialog as a normal xdg-shell window."""
    from PyQt6.QtWidgets import QMessageBox

    QMessageBox.about(
        None,
        "About linxdock",
        f"<b>linxdock</b> v{version}<br><br>"
        "A macOS-style dock panel for Linux.<br>"
        "PyQt6 · Wayland layer-shell / X11",
    )
    _emit(True)


def run_confirm_empty_trash() -> None:
    """Show an Empty Trash confirmation dialog, then empty if confirmed."""
    from PyQt6.QtWidgets import QMessageBox

    msg = QMessageBox(None)
    msg.setWindowTitle("Empty Trash")
    msg.setText("Permanently delete all items in the Trash?")
    msg.setInformativeText("This action cannot be undone.")
    msg.setIcon(QMessageBox.Icon.Warning)
    msg.setStandardButtons(
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel
    )
    msg.setDefaultButton(QMessageBox.StandardButton.Cancel)
    if msg.exec() == QMessageBox.StandardButton.Yes:
        _emit(_do_empty_trash())
    else:
        _emit(False)


def _do_empty_trash() -> bool:
    """Delete all items from the FreeDesktop trash directories.

    Tries ``gio trash --empty`` first; if that fails (exit != 0 or not found),
    falls back to manually removing every entry under
    ``~/.local/share/Trash/files/`` and ``~/.local/share/Trash/info/``.
    """
    import shutil
    import subprocess
    from pathlib import Path

    # --- try gio first ---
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
            return True
        logger.warning(
            "gio trash --empty failed (%d): %s",
            result.returncode,
            result.stderr.strip(),
        )
    except (subprocess.TimeoutExpired, FileNotFoundError) as e:
        logger.warning("gio trash --empty unavailable: %s", e)

    # --- manual fallback: remove files/ and info/ contents ---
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
    return len(errors) == 0


def run_preferences() -> None:
    """Show the Preferences dialog; the dock applies the saved config file."""
    from .config import load_config
    from .preferences import PreferencesDialog

    config = load_config()
    dlg = PreferencesDialog(config, None)
    dlg.exec()
    _emit(True)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(__doc__, file=sys.stderr)
        return 2

    logging.basicConfig(level=logging.INFO)

    # All dialogs need a QApplication (exactly one per process).
    from PyQt6.QtWidgets import QApplication

    _app = QApplication(argv)

    dialog = argv[0]
    if dialog == "properties":
        if len(argv) < 2:
            return 2
        run_properties(argv[1])
        _emit(True)
        return 0
    if dialog == "appchooser":
        exclude = json.loads(argv[1]) if len(argv) > 1 else []
        run_appchooser(exclude)
        return 0
    if dialog == "foldername":
        existing = json.loads(argv[1]) if len(argv) > 1 else []
        run_foldername(existing)
        return 0
    if dialog == "homefolder":
        existing = json.loads(argv[1]) if len(argv) > 1 else []
        run_homefolder(existing)
        return 0
    if dialog == "preferences":
        run_preferences()
        return 0
    if dialog == "about":
        version = argv[1] if len(argv) > 1 else ""
        run_about(version)
        return 0
    if dialog == "confirm_empty_trash":
        run_confirm_empty_trash()
        return 0

    print(f"unknown dialog: {dialog}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())


# ------------------------------------------------------------------ #
#  Parent-side helper (used inside the dock process)
# ------------------------------------------------------------------ #


def spawn_dialog(
    dialog: str, args: "list[str] | None" = None, on_result=None, on_finished=None
) -> "object | None":
    """Run a dialog in a child process with a clean (non-layer-shell) env.

    Args:
        dialog: 'properties' | 'appchooser' | 'foldername' | 'preferences'
        args: extra argv for the dialog
        on_result: callback(result) with the JSON 'result' value (may be None)
        on_finished: callback(exit_code) always invoked at the end

    Returns the QProcess, or None on failure to start.
    """
    import json as _json
    from pathlib import Path

    from PyQt6.QtCore import QProcess, QProcessEnvironment

    args = [str(a) for a in (args or [])]

    pkg = __package__  # 'src.linxdock' (dev) or 'linxdock' (installed)
    proc = QProcess()
    proc.setProgram(sys.executable)
    proc.setArguments(["-m", f"{pkg}.dialog_runner", dialog, *args])

    env = QProcessEnvironment.systemEnvironment()
    env.remove("QT_WAYLAND_SHELL_INTEGRATION")  # child must be a normal window
    env.remove("QT_QPA_PLATFORM")
    proc.setProcessEnvironment(env)

    if pkg and pkg.split(".")[0] == "src":
        # Dev layout: -m needs the project root (parent of 'src') as cwd
        root = Path(__file__).resolve().parents[2]
        proc.setWorkingDirectory(str(root))

    output = bytearray()

    def _on_ready():
        output.extend(bytes(proc.readAllStandardOutput()))

    def _on_done(exit_code, _status):
        result = None
        try:
            lines = bytes(output).decode("utf-8", "replace").strip().splitlines()
            for line in reversed(lines):
                if line.startswith("{"):
                    result = _json.loads(line).get("result")
                    break
        except (ValueError, json.JSONDecodeError, OSError) as e:
            logger.error(f"spawn_dialog: bad child output: {e}")
        if exit_code != 0:
            logger.warning(f"dialog_runner {dialog} exited with {exit_code}")
        if on_result is not None:
            try:
                on_result(result)
            except (TypeError, ValueError, RuntimeError) as e:
                logger.error(f"spawn_dialog on_result: {e}")
        if on_finished is not None:
            on_finished(exit_code)

    proc.readyReadStandardOutput.connect(_on_ready)
    proc.finished.connect(_on_done)
    proc.start()
    if not proc.waitForStarted(3000):
        logger.error(f"spawn_dialog: failed to start {dialog}")
        return None
    logger.info(f"spawn_dialog: started {dialog} (pid {proc.processId()})")
    return proc
