# linxdock Architecture

> See also: [README](../README.md) · [Preferences reference](PREFERENCES_SPEC.md) · [D-Bus API](DBUS_API.md) · [UI/UX Design](UI_UX_DESIGN.md)

This document describes the system architecture, component hierarchy, module organization, and design patterns used in linxdock.

## Table of Contents

1. [Component Hierarchy](#component-hierarchy)
2. [Module Map](#module-map)
3. [Signal/Slot Map](#signalslot-map)
4. [Threading Model](#threading-model)
5. [State Management](#state-management)
6. [CSS/QSS Approach](#cssqss-approach)
7. [Error Handling Strategy](#error-handling-strategy)
8. [Design Patterns](#design-patterns)
9. [Data Flow](#data-flow)

## Component Hierarchy

The PyQt6 widget tree follows a strict hierarchy with clear ownership and lifecycle management:

```
QApplication (singleton, app-level)
│
└── DockWindow (QMainWindow, frameless, always-on-top, transparent)
    │
    ├── DockBar (QWidget, central widget, custom paintEvent)
    │   │
    │   ├── QBoxLayout (QHBoxLayout for bottom, QVBoxLayout for left/right)
    │   │   │
    │   │   ├── PinnedSection (QWidget, container)
    │   │   │   │
    │   │   │   └── AppIcon* (QWidget, draggable, zoomable, multiple instances)
    │   │   │       │
    │   │   │       ├── IconButton (QPushButton, icon display, click handler)
    │   │   │       │   └── QIcon (from theme or file)
    │   │   │       │
    │   │   │       ├── BadgeLabel (QLabel, overlaid, top-right, painted)
    │   │   │       │   └── text: str (badge count or "!")
    │   │   │       │
    │   │   │       ├── ProgressBar (QWidget, custom paintEvent, bottom edge)
    │   │   │       │
    │   │   │       └── RunningDot (painted in AppIcon.paintEvent, bottom center)
    │   │   │
    │   │   ├── SeparatorWidget (QFrame, vertical/horizontal thin line)
    │   │   │
    │   │   ├── RunningSection (QWidget, container)
    │   │   │   │
    │   │   │   └── AppIcon* (running but not pinned, temporary)
    │   │   │
    │   │   ├── SeparatorWidget (QFrame, before trash)
    │   │   │
    │   │   ├── FolderIcon (QWidget, special AppIcon subclass)
    │   │   │   │
    │   │   │   ├── IconButton (shows folder icon)
    │   │   │   │
    │   │   │   └── FolderPopup (QWidget, frameless, popup window)
    │   │   │       │
    │   │   │       └── QGridLayout
    │   │   │           │
    │   │   │           └── AppIcon* (folder contents, 3-4 columns)
    │   │   │
    │   │   └── TrashIcon (QWidget, special icon, drag-accept)
    │   │       │
    │   │       ├── IconButton (trash icon, opens file manager)
    │   │       │
    │   │       └── DragAcceptOverlay (painted indicator when drag hovering)
    │   │
    │   └── WindowPreviewTooltip (QWidget, frameless, cached, shown on hover)
    │       │
    │       ├── QLabel (window thumbnail image)
    │       │
    │       └── QLabel (window title text)
    │
    ├── PreferencesDialog (QDialog, modal, owned by DockWindow)
    │   │
    │   ├── QVBoxLayout
    │   │   │
    │   │   ├── QTabWidget
    │   │   │   │
    │   │   │   ├── AppearanceTab (QWidget)
    │   │   │   │   │
    │   │   │   │   └── QFormLayout
    │   │   │   │       ├── IconSizeRow (QSlider + QSpinBox)
    │   │   │   │       ├── TransparencyRow (QSlider + QLabel)
    │   │   │   │       ├── PositionRow (QComboBox)
    │   │   │   │       ├── BackgroundColorRow (QPushButton → QColorDialog)
    │   │   │   │       ├── BorderRadiusRow (QSpinBox)
    │   │   │   │       └── IconSpacingRow (QSpinBox)
    │   │   │   │
    │   │   │   ├── BehaviorTab (QWidget)
    │   │   │   │   │
    │   │   │   │   └── QFormLayout
    │   │   │   │       ├── AutoHideRow (QCheckBox)
    │   │   │   │       ├── AutoHideDelayRow (QSpinBox, conditional)
    │   │   │   │       ├── ZoomEnabledRow (QCheckBox)
    │   │   │   │       ├── ZoomFactorRow (QDoubleSpinBox, conditional)
    │   │   │   │       ├── ZoomRangeRow (QSpinBox, conditional)
    │   │   │   │       ├── ClickToMinimizeRow (QCheckBox)
    │   │   │   │       ├── BounceOnLaunchRow (QCheckBox)
    │   │   │   │       ├── BounceOnNotifyRow (QCheckBox)
    │   │   │   │       ├── ShowLabelsRow (QCheckBox)
    │   │   │   │       └── LabelFontSizeRow (QSpinBox, conditional)
    │   │   │   │
    │   │   │   └── AdvancedTab (QWidget)
    │   │   │       │
    │   │   │       └── QFormLayout
    │   │   │           ├── RestartNotice (QLabel, styled warning)
    │   │   │           ├── MultiMonitorRow (QComboBox)
    │   │   │           ├── WorkspaceAwarenessRow (QCheckBox)
    │   │   │           └── RightClickRaisesRow (QCheckBox)
    │   │   │
    │   │   └── QDialogButtonBox (OK, Cancel, Apply)
    │   │
    │   └── config: DockConfig (reference to current config)
    │
    └── ContextMenu (QMenu, transient, destroyed after use)
        │
        ├── Icon Context Menu (when right-clicking AppIcon)
        │   ├── Launch (QAction)
        │   ├── Separator (QAction)
        │   ├── .desktop Actions* (QAction, dynamic from .desktop file)
        │   ├── Separator (QAction)
        │   ├── Pin/Unpin (QAction, toggles)
        │   ├── Separator (QAction)
        │   └── Close Window(s) (QAction, only if running)
        │
        └── Empty Area Context Menu (when right-clicking DockBar)
            ├── Add Application... (QAction → file dialog)
            ├── Add Folder... (QAction → custom dialog)
            ├── Separator (QAction)
            ├── Preferences (QAction → PreferencesDialog)
            ├── Separator (QAction)
            └── About (QAction → about dialog)
```

### Component Ownership Rules

1. **DockWindow** owns DockBar and PreferencesDialog
2. **DockBar** owns all AppIcon, FolderIcon, TrashIcon, SeparatorWidget instances
3. **AppIcon** owns its IconButton, BadgeLabel, RunningDot painters
4. **FolderIcon** owns its FolderPopup (created on demand)
5. **ContextMenu** is created transiently and destroyed after use
6. **WindowPreviewTooltip** is owned by DockBar, cached for performance

## Module Map

Each module has a single, well-defined responsibility:

### Core Modules

#### `__init__.py`
**Responsibility:** Package initialization and version export  
**Exports:**
- `__version__`: str — resolved via `importlib.metadata`; falls back to `"0.1.0-dev"` when running from source (package not installed)
- `__app_name__`: str = "linxdock"
- `__author__`: str = "linxdock contributors"

**Dependencies:** `importlib.metadata`  
**Used by:** main.py, setup tools

---

#### `main.py`
**Responsibility:** Application entry point, QApplication setup, signal handling  
**Key Functions:**
- `main() -> int`: Creates QApplication, DockWindow, runs event loop
- `setup_signal_handlers()`: Handles SIGINT/SIGTERM gracefully
- `load_translations()`: Loads Qt translations if available

**Dependencies:** PyQt6.QtWidgets, dock_window, config  
**Execution Flow:**
1. Parse command-line arguments (--config-path, --debug, --version)
2. Set up logging
3. Create QApplication with app ID
4. Load configuration
5. Create DockWindow
6. Register D-Bus service
7. Show window
8. Enter event loop
9. Clean up on exit

---

#### `dock_window.py`
**Responsibility:** Main window management, geometry, always-on-top, strut reservation  
**Classes:**
- `DockWindow(QMainWindow)`: Main application window

**Key Methods:**
- `__init__(config: DockConfig)`: Initialize window, set flags
- `setup_window_flags()`: Frameless, always-on-top, skip taskbar
- `position_dock()`: Calculate and set geometry based on config.position
- `reserve_strut()`: X11 _NET_WM_STRUT_PARTIAL for desktop space reservation
- `toggle_auto_hide()`: Slide in/out animation
- `update_transparency()`: Set window opacity from config
- `handle_config_change(new_config: DockConfig)`: Live reload handler

**Window Flags:**
- `Qt.WindowType.FramelessWindowHint`
- `Qt.WindowType.WindowStaysOnTopHint`
- `Qt.WindowType.Tool` (skip taskbar)
- `Qt.WindowType.X11BypassWindowManagerHint` (optional, for some WMs)

**Attributes:**
- `setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)`
- `setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)`

---

#### `dock_bar.py`
**Responsibility:** Central widget — composes the layout, painting, zoom, and hit-testing mixins; owns the main `_rebuild()` / `_place_hit_widgets()` / `paintEvent()` pipeline.  
**Classes:**
- `DockBar(QWidget)`: Central widget inheriting from `DockBarDragDrop`, `DockBarPinning`, `RunningAppsState`, `DockBarZoom`, `DockBarMouse`, `DockBarPaint`

**Key Methods:**
- `__init__(parent, config: DockConfig)`
- `_rebuild()`: Recreate icon layout from config and running-app state
- `_place_hit_widgets()`: Position all icon widgets by computed layout coordinates
- `paintEvent()`: Draw rounded-rect background with transparency, separator lines, ghost slot

**Layout Management:**
- Pinned section: fixed order, persistent (managed by `DockBarPinning` mixin)
- Running section: dynamic, managed by `RunningAppsState` mixin
- Trash: always last, separated by a larger gap

---

#### `dock_bar_layout.py`
**Responsibility:** Pure layout geometry — slot width computation, panel sizing, ghost-slot injection for drag animations.  
**Key Exports:**
- `SeparatorIcon(QWidget)`: Thin visual separator widget
- `compute_layout(slots, scales, base, spacing, pad, ghost_index, ...)`: Returns `(panel_w, centers, ghost_slot_pos, ghost_prev_slot_pos, real_slot_map)` for horizontal dock
- `compute_layout_vertical(...)`: Same for vertical (left/right) dock
- `panel_left(panel_w, widget_width)`: X offset of panel within full-width widget
- `slot_width(icon, base_size)`: Width of one icon slot at scale 1.0

**Dependencies:** PyQt6.QtCore, PyQt6.QtWidgets  
**Used by:** dock_bar.py

---

#### `dock_bar_pinning.py`
**Responsibility:** Pin/unpin logic, separator tokens, folder management, home-directory folder management, and reorder with animated slide transitions.  
**Classes:**
- `DockBarPinning`: Mixin for `DockBar`

**Key Methods:**
- `pin_app(desktop_path, index)`: Validate and add to `config.pinned_apps`; call `_rebuild()`
- `unpin_app(desktop_path)`: Remove from `config.pinned_apps`; call `_rebuild()`
- `add_separator(index)`: Insert `SEPARATOR_TOKEN` (`"::separator::"`) into pinned list
- `add_folder(name, children)` / `remove_folder(name)` / `add_app_to_folder(...)`
- `add_home_folder(folder_path)` / `remove_home_folder(folder_path)`
- `reorder_pinned_app(desktop_path, new_index)`: Reorder with `QParallelAnimationGroup` animation

**Dependencies:** PyQt6.QtCore (animations), desktop_entry  
**Used by:** dock_bar.py (via mixin inheritance)

---

#### `dock_bar_state.py`
**Responsibility:** Running-app reconciliation — tracks the `running_icons` list, `_last_running` cache, and `_suppress_bounce` flag.  
**Classes:**
- `RunningAppsState`: Mixin for `DockBar`

**Types:**
- `WindowEntry = tuple[int | str, str]` — `(window_id, title)`; window_id is int on X11, UUID string on Wayland
- `RunningAppsMap = dict[str, list[WindowEntry]]`

**Key Methods:**
- `_init_running_apps_state()`: Initialize owned state; called from `DockBar.__init__()`
- `update_running_apps(apps: RunningAppsMap)`: Reconcile pinned and unpinned running icons, trigger bounces for new launches
- `is_app_running(desktop_path)` / `get_window_ids(desktop_path)` / `get_last_running_snapshot()`

**Dependencies:** app_icon, desktop_entry  
**Used by:** dock_bar.py (via mixin inheritance)

---

#### `dock_bar_drag_drop.py`
**Responsibility:** Drag-and-drop event handlers and ghost-slot animation for icon reorder/pin/external drops.  
**Classes:**
- `DockBarDragDrop`: Mixin for `DockBar`

**Key Methods:**
- `dragEnterEvent`, `dragMoveEvent`, `dragLeaveEvent`, `dropEvent`: Handle MIME types `application/x-linxdock-reorder`, `application/x-linxdock-pin`, `application/x-linxpad-desktop-path`, and `text/uri-list`
- `_start_ghost(pixmap, insertion_index, dragged_path)` / `_update_ghost(index)` / `_stop_ghost()`: macOS-style animated placeholder slot
- `_get_drop_index(widget_x)`: Compute target pinned-app insertion index

**Used by:** dock_bar.py (via mixin inheritance)

---

#### `dock_bar_zoom.py`
**Responsibility:** Zoom-scale computation and animation tick.  
**Used by:** dock_bar.py (via mixin inheritance)

---

#### `dock_bar_mouse.py`
**Responsibility:** Mouse-move, enter, and leave events driving zoom and hover state.  
**Used by:** dock_bar.py (via mixin inheritance)

---

#### `dock_bar_paint.py`
**Responsibility:** Custom `paintEvent` helpers — background gradient, separator lines, running-dot indicators, ghost-slot rendering.  
**Used by:** dock_bar.py (via mixin inheritance)

---

#### `app_icon.py`
**Responsibility:** Individual app icon rendering, zoom, bounce, badge, running dot  
**Classes:**
- `AppIcon(QWidget)`: Single application icon with all visual states

**Key Methods:**
- `__init__(app: AppEntry, config: DockConfig)`
- `set_zoom_scale(scale: float)`: Animate icon size change
- `start_bounce()`: Launch/notify bounce animation
- `set_badge_count(count: int)`: Show/hide badge, update text
- `set_progress(progress: float)`: Update progress bar (0.0-1.0, -1=hidden)
- `set_running(running: bool, window_ids: list[int])`: Show/hide running dot
- `update_icon_size(size: int)`: Apply config change
- `launch_app()`: Execute .desktop Exec command
- `show_window_preview()`: Display WindowPreviewTooltip

**Visual Components:**
- **IconButton**: QPushButton with icon, transparent background
- **BadgeLabel**: QLabel, absolute positioned top-right, circular background
- **ProgressBar**: Custom painted QWidget, thin bar at bottom
- **RunningDot**: Painted circle below icon, 4px diameter

**Events:**
- `mousePressEvent()`: Start drag, track click
- `mouseReleaseEvent()`: Launch on click, context menu on right-click
- `mouseMoveEvent()`: Initiate drag if threshold exceeded
- `enterEvent()`: Request zoom, show preview timer
- `leaveEvent()`: Un-zoom, hide preview
- `dragEnterEvent()`: Accept file drops
- `dropEvent()`: Launch app with dropped files

**Animations:**
- Zoom: QPropertyAnimation on `geometry` property, 150ms, OutCubic
- Bounce: QSequentialAnimationGroup, 3 bounces with decreasing height
- Badge appear: QPropertyAnimation on custom `badge_scale` property

---

#### `folder_icon.py`
**Responsibility:** `FolderIcon` and `HomeDirFolderIcon` dock widgets — open/close popup, forward scan results to `HomeFolderPopup`.  
**Classes:**
- `FolderIcon(AppIcon)`: Named-folder icon (backed by a list of .desktop files from config)
- `HomeDirFolderIcon`: Filesystem-directory folder icon; launches `FolderScannerThread` for async scans

**Key Methods:**
- `open_folder()` / `close_folder()`: Show/hide `FolderPopup` or `HomeFolderPopup`
- `_on_scan_complete(files)`: Slot connected to `FolderScannerThread.scan_complete`

---

#### `folder_popup.py`
**Responsibility:** All popup widgets shown when a folder icon is opened.  
**Key Classes:**
- `FolderPopup(QWidget)`: Grid popup for named folders (app tiles)
- `HomeFolderPopup(QWidget)`: Grid/list/fan popup for filesystem folders (file tiles)
- `AppTile`: Single app tile used inside `FolderPopup`
- `_ArcFanWidget`: Arc-fan layout for `HomeFolderPopup` fan view
- `_FileTile` / `_FileRow`: File tiles for grid and list views
- `_LabelPill` / `_IconWidget` / `_OpenFinderBtn`: Accessory widgets

**Key Functions:**
- `_animate_popup_show(widget)` / `_animate_popup_hide(widget, on_finished)`: Show/hide fade-in/out
- `make_open_folder_pixmap(base_pixmap, size)`: Composite the "open folder" badge pixmap

---

#### `folder_scanner.py`
**Responsibility:** Filesystem utilities for folder scanning and file operations.  
**Key Functions:**
- `_recent_files(folder_path, n)`: Return up to *n* regular (non-hidden) files, newest first
- `_open_path(path)`: Open a file or directory via `xdg-open`
- `drop_files_into_folder(urls, dest_folder, move)`: Copy or move dropped `QUrl` files into a directory, with automatic numeric-suffix conflict resolution

---

#### `folder_scanner_thread.py`
**Responsibility:** Off-thread folder scanning to keep the GUI responsive.  
**Classes:**
- `FolderScannerThread(QThread)`: Runs `folder_scanner._recent_files` on a worker thread  
  Signal: `scan_complete(list[Path])`

---

#### `trash_icon.py`
**Responsibility:** System trash interaction, drag-accept for file/app deletion  
**Classes:**
- `TrashIcon(QWidget)`: Special icon always at dock end

**Key Methods:**
- `__init__(config: DockConfig)`
- `open_trash()`: Launch file manager to trash:/// URI
- `handle_file_drop(urls: list[str])`: Move files to trash via GIO
- `handle_app_drop(desktop_path: str)`: Unpin app
- `get_trash_icon()`: Return full/empty icon based on trash state
- `watch_trash()`: Kick off `TrashScannerThread` to check trash state off-thread

**Visual Feedback:**
- Highlight on drag hover (glow effect)
- Icon changes: empty (user-trash) ↔ full (user-trash-full)

**Events:**
- `dragEnterEvent()`: Accept text/uri-list and application/x-linxdock-reorder
- `dropEvent()`: Move files to trash or unpin app
- `mouseReleaseEvent()`: Open trash in file manager

---

#### `trash_scanner_thread.py`
**Responsibility:** Off-thread trash directory scan to keep the GUI responsive.  
**Classes:**
- `TrashScannerThread(QThread)`: Checks `~/.local/share/Trash/files` for items  
  Signal: `scan_complete(bool)` — `True` when trash is empty, `False` otherwise

---

#### `context_menu.py`
**Responsibility:** Right-click menu construction and action handling  
> Desktop entry actions (quicklists) are described in [DESKTOP_ACTIONS.md](DESKTOP_ACTIONS.md).
**Functions:**
- `create_icon_context_menu(icon: AppIcon, parent: QWidget) -> QMenu`
- `create_dock_context_menu(dock_bar: DockBar, parent: QWidget) -> QMenu`

**Icon Context Menu Actions:**
1. **Launch** (if not running)
2. **Separator**
3. **.desktop Actions** (from Desktop Entry spec, e.g., "New Window", "Private Window")
4. **Separator**
5. **Pin to Dock** / **Unpin from Dock** (toggle)
6. **Separator**
7. **Close Window** (if single window)
8. **Close All Windows** (if multiple windows)
9. **Separator**
10. **Properties** (show .desktop file info dialog)

**Dock Context Menu Actions:**
1. **Add Application...** → QFileDialog to select .desktop file
2. **Add Folder...** → Custom dialog to create folder
3. **Add Separator**
4. **Separator**
5. **Preferences** → Open PreferencesDialog
6. **Separator**
7. **About linxdock** → Show about dialog with version, license

---

### Configuration & Data Modules

#### `config.py`
**Responsibility:** TOML configuration loading, saving, validation, defaults  
> See [PREFERENCES_SPEC.md](PREFERENCES_SPEC.md) for the complete reference of every config key and its validation rules.
**Classes:**
- `AppearanceConfig`: Dataclass for appearance settings
- `DockConfig`: Main configuration dataclass

**Functions:**
- `get_config_path() -> Path`: Return ~/.config/linxdock/config.toml
- `get_default_config() -> DockConfig`: Return defaults
- `load_config(path: Path | None = None) -> DockConfig`: Load and validate
- `save_config(config: DockConfig, path: Path | None = None)`: Write TOML atomically via temp file + os.replace()
- `validate_config(config: DockConfig) -> DockConfig`: Clamp/reset invalid values in-place, log warnings, return config

**Validation Rules:**
- `icon_size`: 32 ≤ size ≤ 128
- `transparency`: 0.0 ≤ value ≤ 1.0
- `zoom_factor`: 1.25 ≤ factor ≤ 1.75
- `zoom_range`: 1 ≤ range ≤ 5
- `position`: must be "bottom", "left", "right", or "top"
- `auto_hide_delay_ms`: 0 ≤ delay ≤ 5000
- `border_radius`: 5 ≤ radius ≤ 50
- `icon_spacing`: 0 ≤ spacing ≤ 20
- `label_font_size`: 8 ≤ size ≤ 24

---

#### `desktop_entry.py`
**Responsibility:** .desktop file parsing using XDG standards  
**Classes:**
- `AppEntry`: Dataclass representing a desktop application

**Functions:**
- `parse_desktop_file(path: str) -> AppEntry | None`: Parse single .desktop file
- `get_desktop_entry_name(path: str) -> str`: Extract Name field
- `get_desktop_entry_icon(path: str) -> str`: Extract Icon field
- `get_desktop_entry_exec(path: str) -> str`: Extract Exec field
- `get_desktop_entry_actions(path: str) -> dict[str, str]`: Extract Actions
- `find_desktop_files(search_dirs: list[str] | None = None) -> list[str]`: Search standard dirs
- `match_window_to_desktop(window_class: str, window_name: str) -> str | None`: Find .desktop by WM_CLASS

**AppEntry Dataclass:**
```python
from dataclasses import dataclass, field

@dataclass
class AppEntry:
    desktop_path: str           # Absolute path to .desktop file
    name: str                   # Localized application name
    icon_name: str              # Icon name for QIcon.fromTheme
    icon_path: str | None       # Explicit path fallback
    exec_cmd: str               # Exec command with field codes
    actions: dict[str, str]     # Action name -> Exec command
    is_pinned: bool = False     # Pinned to dock
    is_running: bool = False    # Has running windows
    window_ids: list[int] = field(default_factory=list)  # X11 window IDs
    badge_count: int = 0        # Notification badge (0 = hidden)
    progress: float = -1.0      # Progress bar: 0.0-1.0, -1 = hidden
    is_folder: bool = False     # Is a folder container
    folder_children: list[str] = field(default_factory=list)  # .desktop paths
    startup_wm_class: str | None = None  # StartupWMClass hint
```

---

#### `icon_theme.py`
**Responsibility:** Icon resolution from theme with fallbacks  
**Functions:**
- `get_icon(icon_name: str, size: int, theme: str | None = None) -> QIcon`
- `get_icon_path(icon_name: str, size: int, theme: str | None = None) -> str | None`
- `get_fallback_icon() -> QIcon`: Generic application icon

**Resolution Algorithm:**
1. Try `QIcon.fromTheme(icon_name)`
2. If null, try absolute path (if icon_name starts with /)
3. Try XDG icon theme directories: ~/.icons, /usr/share/icons, /usr/share/pixmaps
4. Try size variations: exact size, larger, smaller
5. Try format variations: .svg, .png, .xpm
6. Fall back to generic application icon: "application-x-executable"

---

### Integration Modules

#### `dbus_adapter.py`
**Responsibility:** D-Bus service registration and method handlers using QtDBus  
> See [DBUS_API.md](DBUS_API.md) for the complete method/signal reference and command-line testing examples.
**Classes:**
- `DockDBusAdapter(QDBusAbstractAdaptor)`: D-Bus interface implementation registered on the session bus; hosted by an internal `_DBusHost` QObject

**Methods (exposed via D-Bus):**
- `PinApp(desktop_path: str) -> str`  ("ok" / "error: <reason>")
- `UnpinApp(desktop_path: str) -> str`  ("ok" / "error: <reason>")
- `GetPinnedApps() -> list[str]`
- `SetBadge(desktop_path: str, count: int) -> str`  (validated 0–999)
- `SetProgress(desktop_path: str, progress: float) -> str`  (validated 0.0–1.0 or -1)
- `BounceApp(desktop_path: str) -> str`
- `UpdateRunningApps(apps: dict[str, list[int]])`
- `Quit()`

**Signals (emitted via D-Bus):**
- `AppPinned(desktop_path: str)`
- `AppUnpinned(desktop_path: str)`
- `DockReady()`

**Note:** Migrated from `dbus-python` to `QtDBus` (`QDBusAbstractAdaptor`); no longer depends on the `dbus` Python package.

---

#### `kwin_backend.py`
**Responsibility:** Running-window tracking on KDE Plasma 6 Wayland via KWin scripting and QtDBus  
**Classes:**
- `KWinBackend(QObject)`: Loads KWin JS monitor/control scripts, owns D-Bus service name, emits `windows_changed(dict)`

**Key Design Points:**
- Each dock instance generates a UUID (`instance_id`) on startup, stored to disk and embedded in every KWin script it loads (UUID-based ownership). `_unload_script()` will not unload a script whose embedded UUID belongs to a different instance, preventing stale-script conflicts when two dock processes coexist briefly.
- Monitor script is a persistent KWin JS file; one-shot control scripts (activate/minimize/close) are cleaned up via an `OneShotDone` D-Bus callback with a 3-second safety-net fallback.
- `plugin_name(base)` scopes every script name under the instance UUID so KWin's script registry never confuses them.

**Key Methods:**
- `start()` / `stop()`: Load/unload KWin scripts and register/unregister D-Bus objects
- `activate(window_id)` / `minimize(window_id)` / `close(window_id)`: One-shot window control
- `get_active_window()`: Return internalId of the active window

---

#### `layer_shell.py`
**Responsibility:** `wlr-layer-shell` Wayland protocol binding for dock anchoring and exclusive-zone reservation  
**Key Functions:**
- `layer_shell_active() -> bool`: Whether the protocol is available
- `apply_layer_shell(qwindow, position, exclusive_zone, size) -> bool`: Apply layer-shell anchoring
- `apply_overlay(qwindow) -> bool`: Apply overlay layer (no exclusive zone)
- `detect_layer_shell_version(lib)` / `get_layer_shell_version()`: Probe the loaded library version
- `_find_layer_shell_symbol(lib, names, description)`: Internal helper that iterates a list of candidate symbol names (including mangled C++ variants) until one resolves, logging a structured fallback report when none match. Consolidates all symbol-resolution logic that was previously scattered across multiple call sites.

---

#### `task_manager.py`
**Responsibility:** Running window detection (X11/Wayland), window state monitoring  
**Classes:**
- `TaskManager(QThread)`: Background thread polling window manager
- `WindowInfo`: Dataclass for window properties

**WindowInfo Dataclass:**
```python
@dataclass
class WindowInfo:
    window_id: int              # X11 window ID or Wayland handle
    title: str                  # Window title
    wm_class: str               # WM_CLASS property
    desktop_path: str | None    # Matched .desktop file
    workspace: int              # Virtual desktop index
    is_minimized: bool
    is_active: bool
```

**TaskManager Methods:**
- `run()`: Main thread loop, polls every 2 seconds
- `get_running_windows_x11() -> list[WindowInfo]`
- `get_running_windows_wayland() -> list[WindowInfo]` (stub for future)
- `match_window_to_desktop(wm_class: str, title: str) -> str | None`

---

#### `animations.py`
**Responsibility:** Reusable animation helpers using QPropertyAnimation  
**Functions:**
- `create_bounce_animation(widget: QWidget, height: int = 20) -> QSequentialAnimationGroup`
- `create_zoom_animation(widget: QWidget, scale: float) -> QPropertyAnimation`
- `create_slide_animation(widget: QWidget, end_pos: QPoint) -> QPropertyAnimation`
- `create_fade_animation(widget: QWidget, end_opacity: float) -> QPropertyAnimation`

---

#### `window_preview.py`
**Responsibility:** X11 window thumbnail capture for hover previews  
**Classes:**
- `WindowPreview(QWidget)`: Tooltip-style preview window
- `ThumbnailCache`: LRU cache for rendered thumbnails

**Functions:**
- `capture_window_thumbnail(window_id: int, max_size: QSize) -> QPixmap | None`
- `create_preview_widget(window_info: WindowInfo) -> WindowPreview`

---

#### `preferences.py`
**Responsibility:** Preferences dialog UI, live config updates  
**Classes:**
- `PreferencesDialog(QDialog)`: Modal settings dialog
- `AppearanceTab(QWidget)`: Appearance settings panel
- `BehaviorTab(QWidget)`: Behavior settings panel
- `AdvancedTab(QWidget)`: Advanced settings panel

**Signals:**
- `config_changed(config: DockConfig)`: Emitted on Apply/OK

---

## Signal/Slot Map

Inter-component signals in the actual codebase:

| Source Class | Signal | Slot Class | Slot Method | Description |
|--------------|--------|------------|-------------|-------------|
| **TaskManager** | `running_apps_changed(dict)` | DockWindow | `_on_running_apps_changed()` | Forwards to `DockBar.update_running_apps()` |
| **KWinBackend** | `windows_changed(dict)` | DockWindow | `_on_running_apps_changed()` | Same path on KWin-backed sessions |
| **PreferencesDialog** | `config_changed(DockConfig)` | context menu | `on_config_changed()` | Calls `DockBar.apply_config()` and `DockWindow.position_dock()` |
| **QFileSystemWatcher** | `fileChanged(str)` | DockWindow | `_on_config_file_changed()` | Debounced live-reload of config.toml |
| **OverlayPopup** | `closed()` | FolderIcon / HomeDirFolderIcon | popup cleanup lambda | Clears the `popup` reference |
| **TrashScannerThread** | `scan_complete(bool)` | TrashIcon | `_on_scan_complete()` | Refresh trash icon state |
| **FolderScannerThread** | `scan_complete(list)` | FolderIcon | `_on_scan_complete()` | Refresh folder fan/grid items |

**Note:** Icon interactions (launch, hover zoom, pin/unpin, drag reorder) do not
use Qt signals. `AppIcon` calls its parent `DockBar` directly
(`handle_icon_hover()`, `handle_icon_leave()`, `unpin_app()`), zoom is applied
via `DockBar._apply_zoom()` on mouse-move events, and pinning/reordering uses
Qt drag-and-drop with the custom `application/x-linxdock-pin` and
`application/x-linxdock-reorder` MIME types.

## Threading Model

### Main Thread (GUI Thread)
- **Runs:** Qt event loop via `QApplication.exec()`
- **Responsibilities:**
  - All widget rendering and event handling
  - User input processing
  - Animation updates
  - D-Bus method calls (synchronous)
- **Rules:** Never block with long operations

### TaskManagerThread (QThread)
- **Runs:** Background polling loop
- **Responsibilities:**
  - Query window manager for running windows
  - Match windows to .desktop files
  - Detect window state changes
- **Communication:** Emits signals to main thread (thread-safe)
- **Poll interval:** 2000ms

### ConfigWatcherThread (QFileSystemWatcher)
- **Runs:** Qt's internal file monitoring thread
- **Responsibilities:** Watch config file for changes
- **Debouncing:** QTimer (500ms) to avoid multiple rapid reloads

### FolderScannerThread (QThread)
- **Runs:** One-shot worker per scan request
- **Responsibilities:** Call `folder_scanner._recent_files()` for a home-directory folder icon
- **Communication:** Emits `scan_complete(list[Path])` to main thread

### TrashScannerThread (QThread)
- **Runs:** One-shot worker per trash-state check
- **Responsibilities:** Check whether `~/.local/share/Trash/files` is empty
- **Communication:** Emits `scan_complete(bool)` to `TrashIcon._on_scan_complete()`

## State Management

### Configuration State
- **Storage:** DockConfig dataclass instance in DockWindow
- **Persistence:** ~/.config/linxdock/config.toml (TOML format)
- **Mutation:** Only via PreferencesDialog or D-Bus API
- **Propagation:** Emit config_changed signal → update all components

### Application State
- **Pinned apps:** List of .desktop paths in config.pinned_apps
- **Running apps:** Dict[str, list[tuple[int | str, str]]] (desktop_path → (window ID, title) tuples) in DockBar
- **Badge counts:** Dict[str, int] stored in AppIcon instances
- **Progress values:** Dict[str, float] stored in AppIcon instances

### UI State
- **Zoom scales:** Computed on every mouse move, not stored
- **Hover state:** Boolean flag in AppIcon
- **Drag state:** Current drag operation in DockBar
- **Auto-hide state:** Enum (VISIBLE, HIDING_TIMER, HIDING, HIDDEN, SHOWING)

### No Global State
- All state is owned by specific objects
- No singleton pattern except QApplication
- No global variables for mutable state

## CSS/QSS Approach

linxdock uses Qt Style Sheets (QSS) for all visual styling.

### Single Style String

Generated dynamically in `dock_window.py` from config:

```python
def get_stylesheet(config: DockConfig) -> str:
    """Generate QSS from config."""
    return f"""
    QWidget#DockBar {{
        background-color: {hex_to_rgba(config.appearance.background_color, config.transparency)};
        border-radius: {config.appearance.border_radius}px;
        border: 1px solid rgba(255, 255, 255, 30);
    }}
    
    QPushButton#IconButton {{
        background-color: transparent;
        border: none;
        padding: {config.appearance.padding}px;
    }}
    
    QPushButton#IconButton:hover {{
        background-color: rgba(255, 255, 255, 20);
        border-radius: 8px;
    }}
    
    QLabel#BadgeLabel {{
        background-color: #f38ba8;
        color: white;
        border-radius: 9px;
        min-width: 18px;
        min-height: 18px;
        font-size: 10px;
        font-weight: bold;
        padding: 0 3px;
    }}
    
    QFrame#Separator {{
        background-color: rgba(255, 255, 255, 50);
        max-width: 1px;
        max-height: 1px;
        margin: 8px 4px;
    }}
    
    QWidget#FolderPopup {{
        background-color: rgba(30, 30, 46, 240);
        border-radius: 12px;
        border: 1px solid rgba(255, 255, 255, 50);
        padding: 12px;
    }}
    """
```

### Object Names for Targeting

All widgets set objectName for QSS selectors:
```python
self.setObjectName("DockBar")
icon_button.setObjectName("IconButton")
```

### Custom Painting

Some elements require manual painting:
- **RunningDot**: Circular indicator, painted with QPainter
- **ProgressBar**: Thin bar with gradient fill
- **DockBar background**: Rounded rectangle with border

## Error Handling Strategy

### Error Categories

#### 1. Fatal Errors (exit application)
- Cannot create QApplication
- Corrupted configuration file (after recovery fails)

#### 2. Non-Fatal Errors (log warning, continue)
- .desktop file parsing error → skip file
- Icon theme resolution failure → use fallback
- D-Bus service registration failure → continue without IPC
- Window preview capture failure → no thumbnail
- Config file missing → use defaults

#### 3. User Errors (show error dialog)
- Cannot pin app (file not found) → QMessageBox.warning
- Cannot launch app (exec failed) → QMessageBox.critical

### Logging Strategy

- **DEBUG:** Verbose info for development
- **INFO:** Normal operations
- **WARNING:** Recoverable errors
- **ERROR:** Serious errors
- **CRITICAL:** Fatal errors

Log to:
1. stderr (immediate feedback)
2. ~/.local/state/linxdock/linxdock.log (persistent)

## Design Patterns

- **Observer Pattern:** Qt signals/slots for config changes, running app updates
- **Factory Pattern:** AppIcon creation, context menu creation
- **Strategy Pattern:** X11 vs Wayland window management
- **Command Pattern:** D-Bus method handlers
- **MVC Pattern:** Model (DockConfig), View (widgets), Controller (DockBar methods)

## Data Flow

### Application Launch Flow

```
User clicks AppIcon
    ↓
AppIcon.mouseReleaseEvent()
    ↓
AppIcon.launch_app()
    ↓
Execute .desktop Exec command via subprocess.Popen()
    ↓
TaskManager detects new window (2s delay)
    ↓
TaskManager.running_apps_changed signal
    ↓
DockBar.update_running_apps()
    ↓
AppIcon.set_running(True, [window_id])
    ↓
AppIcon.start_bounce() (if config.bounce_on_launch)
    ↓
Running dot painted below icon
```

### Drag-to-Pin Flow (from linxpad)

```
User drags app from linxpad
    ↓
linxpad creates QDrag with MIME "application/x-linxpad-desktop-path"
    ↓
User hovers over linxdock DockBar
    ↓
DockBar.dragEnterEvent() → accept if MIME matches
    ↓
DockBar.dragMoveEvent() → show insertion indicator
    ↓
User drops
    ↓
DockBar.dropEvent()
    ↓
DockBar.pin_app(desktop_path)
    ↓
Create new AppIcon widget
    ↓
Insert at drop position
    ↓
Animate other icons sliding
    ↓
Add to config.pinned_apps
    ↓
save_config()
    ↓
Emit AppPinned D-Bus signal (via DockDBusAdapter)
```

### Config Change Flow

```
User opens Preferences dialog
    ↓
PreferencesDialog loads current config
    ↓
User changes icon size slider
    ↓
Slider valueChanged signal
    ↓
SpinBox updated (bidirectional link)
    ↓
User clicks Apply
    ↓
PreferencesDialog.apply_changes()
    ↓
Read all widget values
    ↓
Create new DockConfig instance
    ↓
Emit config_changed signal
    ↓
DockWindow.apply_config()
    ↓
Update window geometry/transparency
    ↓
DockBar receives new config
    ↓
Reapply stylesheet
    ↓
Update all AppIcon sizes
    ↓
Animate resize
    ↓
save_config() (async)
    ↓
Config file written to disk
```

### Zoom Effect Flow

```
Mouse enters DockBar
    ↓
DockBar.mouseMoveEvent(event)
    ↓
cursor_x = event.x()
    ↓
For each AppIcon in layout:
    ↓
    icon_center_x = icon.geometry().center().x()
    ↓
    scale = compute_zoom_scale(cursor_x, icon_center_x, ...)
    ↓
    AppIcon.set_zoom_scale(scale)
    ↓
    QPropertyAnimation on geometry (resize)
    ↓
Animation runs (150ms, OutCubic)
    ↓
Icons larger near cursor, normal far away
    ↓
Mouse leaves DockBar
    ↓
DockBar.leaveEvent()
    ↓
For each AppIcon: set_zoom_scale(1.0)
    ↓
Icons animate back to normal size
```

---

This architecture document provides a complete blueprint for implementing linxdock with clear component boundaries, data flows, and design decisions.
