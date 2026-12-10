# Changelog

> See also: [README](README.md) · [Architecture](doc/ARCHITECTURE.md) · [Preferences reference](doc/PREFERENCES_SPEC.md)

All notable changes to linxdock are documented here.  
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

---

## [0.2.0] — Unreleased

### Fixed

- **Shutdown crash** — removed invalid `kwin_backend.wait()` call; added
  `cleanup_done` idempotency flag so cleanup never runs twice.
- **README configuration examples** — corrected key names (`zoom_scale` →
  `zoom_factor`, `auto_hide_enabled` → `auto_hide`), documented RGBA color
  format, fixed `LINXDOCK_KB` documentation, and noted legacy key migration.
- **Configuration validation** — `pinned_apps`, `pinned_folders`, and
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
