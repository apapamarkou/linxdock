# linxdock Architecture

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

#### `/home/user/Projects/linxdock/src/linxdock/__init__.py`
**Responsibility:** Package initialization and version export  
**Exports:**
- `__version__`: str = "0.1.0"
- `__app_name__`: str = "linxdock"
- `__author__`: str = "linxdock contributors"

**Dependencies:** None  
**Used by:** main.py, setup tools

---

#### `/home/user/Projects/linxdock/src/linxdock/main.py`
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

#### `/home/user/Projects/linxdock/src/linxdock/dock_window.py`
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

#### `/home/user/Projects/linxdock/src/linxdock/dock_bar.py`
**Responsibility:** Icon layout, drag-drop coordination, zoom effect management  
**Classes:**
- `DockBar(QWidget)`: Central widget containing all dock icons

**Key Methods:**
- `__init__(parent, config: DockConfig)`
- `setup_layout()`: Create QHBoxLayout or QVBoxLayout based on position
- `load_pinned_apps()`: Read from config, create AppIcon widgets
- `add_app_icon(app: AppEntry, section: str)`: Create and insert icon
- `remove_app_icon(desktop_path: str)`: Remove and delete icon widget
- `reorder_icon(from_index: int, to_index: int)`: Animate and reorder
- `handle_app_drop(event: QDropEvent)`: Accept drops from linxpad
- `handle_icon_hover(x: int, y: int)`: Update zoom for all icons
- `update_running_apps(apps: dict[str, list[int]])`: Sync running section
- `pin_app(desktop_path: str)`: Add to pinned section, save config
- `unpin_app(desktop_path: str)`: Move to running section or remove

**Custom Painting:**
- `paintEvent()`: Draw rounded rect background with transparency

**Layout Management:**
- Pinned section: fixed order, persistent
- Running section: dynamic, ordered by launch time
- Trash: always last (stretch spacer before it)

---

#### `/home/user/Projects/linxdock/src/linxdock/app_icon.py`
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

#### `/home/user/Projects/linxdock/src/linxdock/folder_icon.py`
**Responsibility:** Folder icon and popup grid management  
**Classes:**
- `FolderIcon(AppIcon)`: Special icon that opens popup
- `FolderPopup(QWidget)`: Frameless popup window with app grid

**FolderIcon Methods:**
- `__init__(name: str, children: list[str], config: DockConfig)`
- `open_folder()`: Show FolderPopup positioned above/beside icon
- `close_folder()`: Hide popup
- `add_app_to_folder(desktop_path: str)`: Insert into folder
- `remove_app_from_folder(desktop_path: str)`: Remove from folder

**FolderPopup Methods:**
- `__init__(parent, apps: list[AppEntry], config: DockConfig)`
- `setup_grid()`: Create QGridLayout with AppIcon widgets (3-4 columns)
- `position_near_icon(icon_rect: QRect)`: Smart positioning algorithm
- `handle_click_outside()`: Close popup when focus lost

**Folder Format in Config:**
```toml
[pinned.folders]
"Development" = ["/usr/share/applications/code.desktop", ...]
"Games" = ["/usr/share/applications/steam.desktop", ...]
```

---

#### `/home/user/Projects/linxdock/src/linxdock/trash_icon.py`
**Responsibility:** System trash interaction, drag-accept for file/app deletion  
**Classes:**
- `TrashIcon(QWidget)`: Special icon always at dock end

**Key Methods:**
- `__init__(config: DockConfig)`
- `open_trash()`: Launch file manager to trash:/// URI
- `handle_file_drop(urls: list[str])`: Move files to trash via GIO
- `handle_app_drop(desktop_path: str)`: Unpin app
- `get_trash_icon()`: Return full/empty icon based on trash state
- `watch_trash()`: Monitor trash directory for changes

**Visual Feedback:**
- Highlight on drag hover (glow effect)
- Icon changes: empty (user-trash) ↔ full (user-trash-full)

**Events:**
- `dragEnterEvent()`: Accept text/uri-list and application/x-linxdock-reorder
- `dropEvent()`: Move files to trash or unpin app
- `mouseReleaseEvent()`: Open trash in file manager

---

#### `/home/user/Projects/linxdock/src/linxdock/context_menu.py`
**Responsibility:** Right-click menu construction and action handling  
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

#### `/home/user/Projects/linxdock/src/linxdock/config.py`
**Responsibility:** TOML configuration loading, saving, validation, defaults  
**Classes:**
- `AppearanceConfig`: Dataclass for appearance settings
- `DockConfig`: Main configuration dataclass

**Functions:**
- `get_config_path() -> Path`: Return ~/.config/linxdock/config.toml
- `get_default_config() -> DockConfig`: Return defaults
- `load_config(path: Path | None = None) -> DockConfig`: Load and validate
- `save_config(config: DockConfig, path: Path | None = None)`: Write TOML
- `validate_config(config: DockConfig) -> tuple[bool, list[str]]`: Check constraints
- `merge_configs(base: DockConfig, override: DockConfig) -> DockConfig`: Merge two configs

**Validation Rules:**
- `icon_size`: 32 ≤ size ≤ 128
- `transparency`: 0.0 ≤ value ≤ 1.0
- `zoom_factor`: 1.0 ≤ factor ≤ 2.5
- `zoom_range`: 1 ≤ range ≤ 5
- `position`: must be "bottom", "left", or "right"
- `auto_hide_delay_ms`: 0 ≤ delay ≤ 5000
- `border_radius`: 0 ≤ radius ≤ 32
- `icon_spacing`: 0 ≤ spacing ≤ 20
- `label_font_size`: 8 ≤ size ≤ 24

---

#### `/home/user/Projects/linxdock/src/linxdock/desktop_entry.py`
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

#### `/home/user/Projects/linxdock/src/linxdock/icon_theme.py`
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

#### `/home/user/Projects/linxdock/src/linxdock/dbus_service.py`
**Responsibility:** D-Bus service registration and method handlers  
**Classes:**
- `DockDBusService(QObject)`: D-Bus interface implementation

**Methods (exposed via D-Bus):**
- `PinApp(desktop_path: str) -> str`  ("ok" / "error: <reason>")
- `UnpinApp(desktop_path: str) -> str`  ("ok" / "error: <reason>")
- `GetPinnedApps() -> list[str]`
- `SetBadge(desktop_path: str, count: int) -> str`  (validated 0-999)
- `SetProgress(desktop_path: str, progress: float) -> str`  (validated 0.0-1.0 or -1)
- `BounceApp(desktop_path: str) -> str`
- `UpdateRunningApps(apps: dict[str, list[int]])`
- `Quit()`

**Signals (emitted via D-Bus):**
- `AppPinned(desktop_path: str)`
- `AppUnpinned(desktop_path: str)`
- `DockReady()`

---

#### `/home/user/Projects/linxdock/src/linxdock/task_manager.py`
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

#### `/home/user/Projects/linxdock/src/linxdock/animations.py`
**Responsibility:** Reusable animation helpers using QPropertyAnimation  
**Functions:**
- `create_bounce_animation(widget: QWidget, height: int = 20) -> QSequentialAnimationGroup`
- `create_zoom_animation(widget: QWidget, scale: float) -> QPropertyAnimation`
- `create_slide_animation(widget: QWidget, end_pos: QPoint) -> QPropertyAnimation`
- `create_fade_animation(widget: QWidget, end_opacity: float) -> QPropertyAnimation`

---

#### `/home/user/Projects/linxdock/src/linxdock/window_preview.py`
**Responsibility:** X11 window thumbnail capture for hover previews  
**Classes:**
- `WindowPreview(QWidget)`: Tooltip-style preview window
- `ThumbnailCache`: LRU cache for rendered thumbnails

**Functions:**
- `capture_window_thumbnail(window_id: int, max_size: QSize) -> QPixmap | None`
- `create_preview_widget(window_info: WindowInfo) -> WindowPreview`

---

#### `/home/user/Projects/linxdock/src/linxdock/preferences.py`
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

Comprehensive list of all inter-component signals and their handlers:

| Source Class | Signal | Slot Class | Slot Method | Description |
|--------------|--------|------------|-------------|-------------|
| **TaskManager** | `running_apps_changed(dict)` | DockBar | `update_running_apps()` | Update running section |
| **TaskManager** | `window_minimized(int)` | DockBar | `handle_window_minimized()` | Trigger minimize animation |
| **TaskManager** | `window_activated(int)` | DockBar | `handle_window_activated()` | Update active indicator |
| **AppIcon** | `clicked()` | AppIcon | `launch_app()` | Launch or raise window |
| **AppIcon** | `pin_toggled(str)` | DockBar | `handle_pin_toggle()` | Move icon between sections |
| **AppIcon** | `drag_started(AppIcon)` | DockBar | `handle_icon_drag_start()` | Show drop indicators |
| **AppIcon** | `zoom_requested(float)` | DockBar | `update_zoom_scales()` | Recalculate all icon zooms |
| **DockBar** | `app_pinned(str)` | DockDBusService | `emit_app_pinned()` | Broadcast D-Bus signal |
| **DockBar** | `app_unpinned(str)` | DockDBusService | `emit_app_unpinned()` | Broadcast D-Bus signal |
| **DockBar** | `config_changed(DockConfig)` | DockWindow | `handle_config_change()` | Reload window settings |
| **PreferencesDialog** | `config_changed(DockConfig)` | DockWindow | `apply_config()` | Apply new config |
| **QFileSystemWatcher** | `fileChanged(str)` | ConfigManager | `reload_config()` | Auto-reload on file change |
| **FolderIcon** | `clicked()` | FolderIcon | `open_folder()` | Show folder popup |
| **FolderPopup** | `app_launched(str)` | FolderPopup | `close()` | Hide popup after launch |
| **TrashIcon** | `files_dropped(list[str])` | TrashIcon | `move_to_trash()` | Move files to trash |
| **DockWindow** | `position_changed()` | DockBar | `reposition_icons()` | Re-layout for new position |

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

## State Management

### Configuration State
- **Storage:** DockConfig dataclass instance in DockWindow
- **Persistence:** ~/.config/linxdock/config.toml (TOML format)
- **Mutation:** Only via PreferencesDialog or D-Bus API
- **Propagation:** Emit config_changed signal → update all components

### Application State
- **Pinned apps:** List of .desktop paths in config.pinned_apps
- **Running apps:** Dict[str, list[int]] (desktop_path → window IDs) in DockBar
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
Emit app_pinned signal
    ↓
DockDBusService.AppPinned D-Bus signal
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
    scale = zoom_scale(cursor_x, icon_center_x, ...)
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
