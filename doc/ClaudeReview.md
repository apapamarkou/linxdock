
# Review of linxdock

linxdock is a macOS-style dock for KDE Plasma 6 on Wayland. It's about 7,000 lines of Python (PyQt6, layer-shell through ctypes, KWin scripting for window tracking), plus about 5,500 lines of docs and 75 tests. The architecture is sensible and the code is mostly readable. The weak points are a shutdown bug, a README that doesn't match the config schema, and some resource and robustness gaps.

**What I could check:** `ruff` passes cleanly and everything byte-compiles. I couldn't run the test suite, because PyQt6 and `tomli_w` aren't installed here and package installs are blocked. I never ran the dock itself, since it needs a live KDE Wayland session, so none of the runtime behaviour below has been observed. I ran the config loader on its own with a stub for `tomli_w`.

## Bugs

1. **Quit raises an error (`dock_window.py:375`).** `_cleanup` calls `self.kwin_backend.wait(1000)`, but `KWinBackend` is a plain `QObject`, not a `QThread`, so it has no `wait()`. This runs in the `aboutToQuit` slot, and PyQt6 aborts the process on an unhandled exception in a slot. As a result, shutdown can end in a crash, and the KWin scripts may not be unloaded cleanly. Deleting that line fixes it. `stop()` is also called three times on quit (`main.py`, `_cleanup`, `closeEvent`), which is harmless but untidy.

2. **The README example config doesn't work.** I fed it to `load_config` and got these results:
   - `zoom_scale` and `auto_hide_enabled` are ignored. The real keys are `zoom_factor` and `auto_hide`.
   - `indicator_color` is ignored.
   - `background_color = "rgba(…)"` is rejected, because validation only accepts `#rrggbb`. The colour falls back to the default.
   
   A user who copies the README gets none of their settings. `LINXDOCK_KB=1` is documented as "log KWin messages", but the code only reads `LINXDOCK_KB=none`, which disables keyboard focus for the dock.

3. **Bad config values can crash startup or reload.**
   - `pinned_apps = [1]` raises an uncaught `TypeError` in `validate_config`. The reload path catches only `OSError`, `ValueError` and `KeyError`.
   - `zoom_range` is never validated, although the specs say 1–5. I loaded `zoom_range = 99` and it went through unchanged.
   - Nothing type-checks `pinned_apps`, `pinned_folders` or `home_folder_views`.

4. **Exec field-code handling is naive** (`app_icon.py:launch_app`, `context_menu.py:launch_action_cmd`).
   - It strips `" %f"` and similar tokens by string replacement. Codes like `--url=%u`, a quoted `"%f"`, or a leading `%F` are left in, so the app gets a literal `%u`.
   - `%%` isn't handled.
   - `Terminal=true` and `Path=` are ignored. Terminal apps launch without a terminal.
   
   `Gio.AppInfo` is already available through PyGObject. It would handle all of this correctly.

## Reliability and design

- **GLib is polled every 10 ms** (`main.py`) just to service dbus-python. That's about 100 wakeups a second while idle, which is a battery cost for a dock. Using QtDBus for the service as well would remove the GLib dependency. It's also why `PyGObject` and `dbus-python` are required.
- **Config saves are not atomic.** `save_config` writes straight to the file. A crash mid-write truncates the user's config, and the watcher can then reload the half-written file. A temp file plus `os.replace` fixes this. `get_config_path()` also creates directories every time it is called.
- **The dock can't tell its own KWin script from a stale one.** The one-shot window-control scripts rely on a 1.5 s timer plus `/Scripting start`, which re-runs every loaded script. The code comments show this was fragile in practice. The whole backend also hinges on KWin delivering `callDBus` to the name owner. It's well documented in the comments, but it's the most brittle part of the project.
- **The layer-shell integration calls mangled C++ symbols through ctypes.** For example `_ZN12LayerShellQt6Window10setAnchorsE6QFlagsINS0_6AnchorEE`. It's guarded and falls back gracefully, but any ABI or version change in layer-shell-qt silently breaks positioning. The same symbol lookup is copy-pasted across four functions and should be one helper. The comment "verified against /usr/lib/…" pins it to one distro.
- **Main-thread file I/O.**
  - `_recent_files` in `folder_icon.py` scans and `stat`s every file in a folder synchronously.
  - The trash icon does `iterdir()` on each update.
  - Large folders on slow or network disks will stall the UI.
  - `watchdog` is a declared dependency but is never imported. Either use it for the trash and folder refresh, or drop it.
- **Dead code (resolved):** `apply_dialog_layer`, `set_keyboard_interactivity`, `_run_script_by_id` and the `else` branch in `position_dock` (Wayland without layer-shell) were removed as dead code.
- **The D-Bus API is unauthenticated.** That's normal for a session bus, but `SetBadge` and `SetProgress` do no input validation. `Quit` also has no guard, so any session process can quit the dock.

## Code structure

- `dock_bar.py` (1,716 lines) and `folder_icon.py` (1,920 lines, 17 classes) are too big. `from .config import save_config` is repeated inside about 11 methods. A single `_persist()` helper would remove that.
- `main.py` calls `importlib.metadata.version("linxdock")`. This raises if the app is run from source without `pip install -e`, but `make run` and the docs suggest running it that way.
- Naming is inconsistent. KWin used `com.example.linxdock` (now standardised to `io.github.linxdock`), and the README still points at `github.com/yourusername`. `update_running_apps` is typed `dict[str, list[int]]`, but it actually receives lists of `(id, title)` tuples.
- The type hints and logging are generally good. The broad `except` clauses are narrow and deliberate, which is good.

## Tests

- Of the 75 tests, `test_config`, `test_desktop_entry`, `test_desktop_actions`, `test_desktop_index` and `test_icon_theme` cover the pure logic. `test_dock_bar` needs pytest-qt.
- Nothing covers `kwin_backend`, `layer_shell`, `dbus_service`, `trash_icon` or `folder_icon`.
- The config tests don't cover bad types or the README example. A test that loads the README's TOML would have caught problem 2.
- There's no CI config in the archive.

## Documentation

The docs are extensive and well organised, but they have drifted from the code. Some of them (`SPEC.md`, `PREFERENCES_SPEC.md`) are design documents with sample code rather than documentation of the current behaviour. For example, the specs say `zoom_range` is validated, but the code doesn't do it. I'd label them as historical or regenerate them from the code.

## Suggested order of fixes

1. Remove `kwin_backend.wait()`.
2. Fix the README example and the `LINXDOCK_KB` description.
3. Harden `load_config` so bad types fall back to defaults, and validate `zoom_range`.
4. Write the config file atomically.
5. Replace the Exec parsing with `Gio.AppInfo`, or implement the full Desktop Entry field-code rules.
6. Add tests for the README config and for config edge cases.

