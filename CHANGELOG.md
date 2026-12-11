# Changelog

> See also: [README](README.md) · [Architecture](doc/ARCHITECTURE.md) · [Preferences reference](doc/PREFERENCES_SPEC.md)

All notable changes to linxdock are documented here.  
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

---

## [0.3.0] — Unreleased

### Added

- **Standalone preferences app** — `linxdock-preferences` runs as a separate process with single-instance enforcement (raises the existing window if already open). Settings apply immediately via a 150 ms debounce save; the dock reloads via file-watcher without restarting.
- **Folder popup improvements** — subdirectories are listed before files; full-name tooltips appear on truncated entries; "Open in file manager" raises an existing file manager window rather than opening a new one; grid spacing increased for readability.
- **File drops on the Trash icon** — dragging files onto the Trash moves them to `~/.local/share/Trash`. Trash drops are not confirmed (the `confirm_trash_drop` setting was removed; **Empty Trash** keeps its confirmation).
- **File drops on home-folder icons** — dragging files onto a pinned home folder moves them into that folder with no-overwrite protection.
- **File drops on App icons** — dragging files onto an application icon launches the app with the dropped file paths as arguments, correctly expanding `.desktop` `%f`/`%u`/`%F`/`%U` field codes.
- **Folder drag-reorder** — pinned home folders can be reordered by drag-and-drop using the `application/x-linxdock-folder` MIME type; order is persisted to config.
- **SVG icons** — `linxdock.svg` and `linxdock-preferences.svg` added to `src/linxdock/icons/`; both are installed to the hicolor icon theme.
- **Desktop files** — `linxdock.desktop` and `linxdock-preferences.desktop` register both apps in the system application menu.
- **Packaging scripts** — `make packages` builds `.deb`, Fedora/openSUSE `.rpm`, Arch `PKGBUILD`, AppImage, and source tarball. `make package` runs an interactive format selector. `make test-packages` validates built packages.
- **External drops** — dropping an external directory onto the dock pins it as a folder; dropping a `.desktop` file pins that app. A ghost icon is shown only while the drop is valid.
- **InlineTooltip** — tooltips render via `InlineTooltip` and no longer flash.

### Removed
- **Properties** menu item removed from context menus.
- **`confirm_trash_drop`** setting removed from `DockConfig` and Preferences; the key is silently ignored if present. **Empty Trash** still asks for confirmation.- **App folders** — named folders of pinned applications (the "drag icons here" folder), the `pinned_folders` config key, and the "Add Folder" name dialog for app folders are removed. Home-directory folders are unchanged.

### Fixed

- **Trash drop** — dropping a pinned icon on the Trash only unpins it; nothing is deleted.
- **Trash click** — opens the trash in the default file manager.
- **Preferences** — opens in-process from the dock menu.
- **Launched apps** — apps started from the dock survive the dock exiting.
- **File manager** — an existing file manager window is raised instead of opening a new one.
- **Zoom reset on window appearance** — hover zoom state is now preserved when a launched app's window appears or running-app state changes (`_refresh_zoom` replaces `_reset_scales`).
- **Zoom during launch bounce** — the bounce animation no longer resets zoom; the bounce stops only when the window is ready.
- **Drag-drop slot clamping** — pinned-app drop slots are clamped to the Pinned Zone boundaries; dragging outside the zone no longer creates out-of-bounds insertions.
- **Trash delete visual** — the trash "delete" highlight is shown only when the cursor is directly over the Trash icon, not during all drags.
- **Context menu position** — the empty-area context menu now opens at the cursor position and is clamped to the screen edge.

### Changed

- **Config migration removed** — legacy keys `zoom_scale` and `auto_hide_enabled` are no longer migrated; unknown keys are silently ignored and logged.
- **Preferences UI** — OK / Apply / Cancel buttons removed; the dialog saves on every change.

---

## [0.2.0] — Unreleased

### Fixed

- **Shutdown crash** — removed invalid `kwin_backend.wait()` call; added
  `cleanup_done` idempotency flag so cleanup never runs twice.
- **README configuration examples** — corrected key names (`zoom_scale` →
  `zoom_factor`, `auto_hide_enabled` → `auto_hide`), documented RGBA color
  format, fixed `LINXDOCK_KB` documentation, and noted legacy key migration.
- **Configuration validation** — `pinned_apps` and
  `home_folder_views` now reject entries with wrong types instead of crashing;
  `zoom_range` validation no longer hardcodes the value to 3; `TypeError` added
  to config-reload exception handling.
- **Exec field-code handling** — launch now goes through `Gio.DesktopAppInfo`,
  which correctly expands `%f`, `%u`, `%F`, `%U`, `%%`, respects `Terminal=true`,
  and honours the `Path=` working-directory field.
- **Layer-shell symbol lookup** — duplicate lookup code consolidated into a
  helper; version detection added; multiple symbol name variants tried so the
  correct symbol is found across different compositor versions.
- **Version detection** — `importlib.metadata.version()` is now wrapped in
  `try/except`; falls back to `"0.1.0-dev"` and logs a warning when package
  metadata is absent (e.g. editable installs without build).
- **Naming inconsistencies** — D-Bus service name standardised to
  `io.github.linxdock` throughout; README repository URL corrected;
  `update_running_apps` type hints fixed.

### Changed

- **Atomic configuration saves** — `save_config()` writes to a `.tmp` file then
  calls `os.replace()`, preventing config corruption on a mid-write crash;
  reloads are debounced; a `_saving_config` flag suppresses spurious
  file-watcher triggers.
- **Reduced idle CPU usage** — D-Bus service migrated from `dbus-python` /
  GLib polling (10 ms `QTimer`) to `PyQt6.QtDBus.QDBusAbstractAdaptor`; the
  process now wakes only on actual D-Bus messages, cutting idle CPU from ~1 %
  to < 0.1 %.
- **KWin script identification** — each dock instance is assigned a UUID stored
  in `~/.local/state/linxdock/instance.id`; only the script matching that UUID
  is unloaded on exit, preventing interference with other dock instances.
- **D-Bus input validation** — path arguments are validated; badge count is
  clamped to 0–999; progress is validated to 0.0–1.0 or −1; invalid calls
  return structured error responses and are logged.
- **Large module refactoring** — `dock_bar.py` split into
  `dock_bar_layout.py`, `dock_bar_pinning.py`, and `dock_bar_state.py`;
  `folder_icon.py` split into `folder_popup.py` and `folder_scanner.py`;
  `_persist()` helper added to consolidate state-persistence calls.
- **Async file operations** — `FolderScannerThread` and `TrashScannerThread`
  converted to `QThread` subclasses so folder and trash scans run off the main
  thread and no longer block the UI.

### Added

- **Legacy config key migration** — `zoom_scale` and `auto_hide_enabled` are
  silently migrated to `zoom_factor` and `auto_hide` on load.
- **Expanded test coverage** — new test files for `kwin_backend`, `layer_shell`,
  `dbus_service`, `trash_icon`, and `folder_icon`; CI configuration updated to
  run them.
- **CHANGELOG** — this file.

### Removed

- **Dead code** — `apply_dialog_layer`, `set_keyboard_interactivity`,
  `_run_script_by_id`, and an unreachable Wayland fallback branch removed.
- **PyGObject / dbus-python dependencies** — no longer required after the
  QtDBus migration.

---

### Documentation updates (0.2.0)

- [`SPEC.md`](doc/SPEC.md) — historical disclaimer added; file is now descriptive, not
  prescriptive.
- [`PREFERENCES_SPEC.md`](doc/PREFERENCES_SPEC.md) — regenerated to match current config keys and
  defaults.
- [`DEPENDENCIES.md`](doc/DEPENDENCIES.md) — updated to reflect removed PyGObject/dbus-python and
  added QtDBus dependency.
- [`ARCHITECTURE.md`](doc/ARCHITECTURE.md) — updated module list and descriptions to match the
  post-refactor file layout.

---

*History prior to 0.2.0 not recorded — project pre-dates this changelog.*
