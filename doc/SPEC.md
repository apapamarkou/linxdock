> **⚠️ Historical Design Document**
> This document reflects the original design intent and may not accurately reflect the current implementation.
> For current configuration options, see [PREFERENCES_SPEC.md](PREFERENCES_SPEC.md). For the current architecture, see [ARCHITECTURE.md](ARCHITECTURE.md).

# linxdock Functional Specification

This document provides detailed functional specifications for all features in linxdock. Each feature includes user stories, acceptance criteria, edge cases, data structures, and relevant PyQt6 classes.

## Table of Contents

1. [Configuration Schema](#configuration-schema)
2. [Data Structures](#data-structures)
3. [Feature Specifications](#feature-specifications)

## Configuration Schema

Complete TOML configuration file structure with all supported keys:

```toml
[dock]
position = "bottom"          # bottom | left | right
icon_size = 48               # 32-128 pixels
auto_hide = false            # boolean
auto_hide_delay_ms = 300     # 0-5000 milliseconds
transparency = 0.85          # 0.0-1.0 (0=invisible, 1=opaque)
zoom_enabled = true          # boolean
zoom_factor = 1.5            # 1.25-1.75 (multiplier)
zoom_range = 3               # 1-5 (number of icons affected)
show_labels = false          # boolean
label_font_size = 11         # 8-24 pixels

[dock.appearance]
background_color = "#1e1e2e" # hex color string
border_radius = 16           # 5-50 pixels
padding = 8                  # 0-32 pixels
icon_spacing = 6             # 0-20 pixels

[pinned]
apps = []                    # list of absolute .desktop file paths

[pinned.folders]
# Folder name = list of .desktop paths
# Example:
# "Development" = ["/usr/share/applications/code.desktop"]

[behavior]
click_to_minimize = true     # boolean: click running app to minimize
right_click_raises = false   # boolean: right-click raises windows
bounce_on_launch = true      # boolean: bounce when app launches
bounce_on_notify = true      # boolean: bounce on notification
```

## Data Structures

### AppEntry Dataclass

Python dataclass representing a desktop application:

```python
from dataclasses import dataclass, field

@dataclass
class AppEntry:
    """Represents a desktop application with all its metadata."""
    
    # Core identification
    desktop_path: str           # Absolute path: /usr/share/applications/firefox.desktop
    name: str                   # Localized name: "Firefox Web Browser"
    icon_name: str              # Icon name for theme: "firefox"
    icon_path: str | None       # Explicit icon path fallback: "/usr/share/pixmaps/firefox.png"
    exec_cmd: str               # Exec command: "firefox %u"
    
    # Desktop Entry metadata
    actions: dict[str, str] = field(default_factory=dict)  # {"New Window": "firefox --new-window"}
    startup_wm_class: str | None = None  # StartupWMClass hint for window matching
    
    # Runtime state
    is_pinned: bool = False     # Pinned to dock (persistent)
    is_running: bool = False    # Has running windows
    window_ids: list[int] = field(default_factory=list)  # X11 window IDs
    
    # Visual indicators
    badge_count: int = 0        # Notification badge (0 = hidden)
    progress: float = -1.0      # Progress bar: 0.0-1.0, -1 = hidden
    
    # Folder support
    is_folder: bool = False     # Is this a folder container
    folder_children: list[str] = field(default_factory=list)  # .desktop paths in folder
```

### DockConfig Dataclass

Python dataclass for configuration:

```python
from dataclasses import dataclass, field

@dataclass
class AppearanceConfig:
    """Visual appearance settings."""
    background_color: str = "#1e1e2e"
    border_radius: int = 16
    padding: int = 8
    icon_spacing: int = 6

@dataclass
class DockConfig:
    """Main configuration for linxdock."""
    
    # Position and size
    position: str = "bottom"         # "bottom" | "left" | "right"
    icon_size: int = 48              # 32-128
    
    # Auto-hide behavior
    auto_hide: bool = False
    auto_hide_delay_ms: int = 300    # 0-5000
    
    # Visual effects
    transparency: float = 0.85       # 0.0-1.0
    zoom_enabled: bool = True
    zoom_factor: float = 1.5         # 1.25-1.75
    zoom_range: int = 3              # 1-5
    
    # Labels
    show_labels: bool = False
    label_font_size: int = 11        # 8-24
    
    # Behavior
    click_to_minimize: bool = True
    right_click_raises: bool = False
    bounce_on_launch: bool = True
    bounce_on_notify: bool = True
    
    # Appearance
    appearance: AppearanceConfig = field(default_factory=AppearanceConfig)
    
    # Pinned apps
    pinned_apps: list[str] = field(default_factory=list)
    pinned_folders: dict[str, list[str]] = field(default_factory=dict)
```

### WindowInfo Dataclass

Python dataclass for window information:

```python
@dataclass
class WindowInfo:
    """Information about a running window."""
    window_id: int              # X11 window ID (XID)
    title: str                  # Window title: "Mozilla Firefox"
    wm_class: str               # WM_CLASS property: "firefox"
    desktop_path: str | None    # Matched .desktop file (can be None)
    workspace: int              # Virtual desktop index (0-based)
    is_minimized: bool          # Window is minimized/hidden
    is_active: bool             # Window has keyboard focus
```

## Feature Specifications

### Feature 1: Pinned App Icons

**User Story:** As a user, I can pin my favorite applications to the dock so they're always accessible.

**Acceptance Criteria:**
1. Pinned apps appear in the left section of the dock (or top for vertical orientation)
2. Pinned apps persist across sessions (saved to config.toml)
3. Apps can be pinned via:
   - Drag from linxpad
   - Right-click running app → "Pin to Dock"
   - D-Bus API call
4. Pinned apps show their icon from the icon theme
5. Pinned apps remain visible even when not running

**Edge Cases:**
- .desktop file doesn't exist → show error dialog, don't add to config
- .desktop file is invalid → log warning, skip icon
- Icon not found in theme → use generic application icon
- Duplicate pin attempt → ignore silently (idempotent)
- Maximum 50 pinned apps → show warning dialog on 51st

**Data Structure:** `config.pinned_apps: list[str]`

**PyQt6 Classes:**
- `QWidget` (AppIcon container)
- `QPushButton` (icon button)
- `QIcon.fromTheme()` (icon resolution)
- `QHBoxLayout` / `QVBoxLayout` (layout management)

**Implementation Notes:**
```python
def pin_app(self, desktop_path: str) -> bool:
    """Pin application to dock."""
    if desktop_path in self.config.pinned_apps:
        return False  # Already pinned
    
    if len(self.config.pinned_apps) >= 50:
        QMessageBox.warning(self, "Too Many Pinned Apps", 
                          "Maximum 50 pinned apps allowed.")
        return False
    
    # Verify .desktop file exists
    if not Path(desktop_path).exists():
        QMessageBox.critical(self, "File Not Found",
                           f"{desktop_path} does not exist.")
        return False
    
    # Parse .desktop file
    app_entry = parse_desktop_file(desktop_path)
    if not app_entry:
        QMessageBox.warning(self, "Invalid Desktop File",
                          f"Could not parse {desktop_path}")
        return False
    
    # Add to config
    self.config.pinned_apps.append(desktop_path)
    save_config(self.config)
    
    # Create icon widget
    icon = AppIcon(app_entry, self.config)
    self.pinned_section_layout.addWidget(icon)
    
    return True
```

---

### Feature 2: Running App Indicators

**User Story:** As a user, I can see which applications are currently running by looking for a visual indicator below their icons.

**Acceptance Criteria:**
1. Running apps show a small colored dot below the icon (4px diameter)
2. Dot color matches accent color (default: white with 80% opacity)
3. Running apps that aren't pinned appear in the running section
4. Dot appears within 2 seconds of app launch
5. Dot disappears when app closes all windows

**Edge Cases:**
- App launches but TaskManager hasn't detected it yet → no dot (acceptable 2s delay)
- App forks to background process → still shows running (follows window, not process)
- Multiple windows for same app → single dot (not multiple)
- App minimized → dot still visible
- App on different workspace → dot visible (workspace awareness is separate feature)

**Data Structure:** `app_entry.window_ids: list[int]`

**PyQt6 Classes:**
- `QPainter` (custom painting)
- `QPen`, `QBrush` (drawing tools)
- `QColor` (color management)

**Implementation Notes:**
```python
class AppIcon(QWidget):
    def paintEvent(self, event):
        super().paintEvent(event)
        
        if self.app_entry.is_running:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            
            # Calculate dot position (centered below icon)
            icon_rect = self.icon_button.geometry()
            dot_x = icon_rect.center().x() - 2  # 4px diameter / 2
            dot_y = self.height() - 6           # 6px from bottom
            
            # Draw dot
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 204))  # 80% opacity
            painter.drawEllipse(dot_x, dot_y, 4, 4)
```

---

### Feature 3: Trash Icon

**User Story:** As a user, I can access the system trash by clicking the trash icon at the far right of the dock.

**Acceptance Criteria:**
1. Trash icon always appears at the far right (or bottom for vertical orientation)
2. Trash icon cannot be moved or removed
3. Click opens file manager to trash:/// location
4. Icon changes between empty (user-trash) and full (user-trash-full) states
5. Accepts drag-drop of files to move them to trash
6. Accepts drag-drop of pinned app icons to unpin them

**Edge Cases:**
- Trash directory doesn't exist → create it (~/.local/share/Trash)
- File manager doesn't support trash:/// → fall back to file path
- Drag app to trash when only 1 pinned app → allow (no minimum)
- Drag running app to trash → unpin but don't close windows
- Insufficient permissions to trash file → show error dialog

**Data Structure:** None (always present, not in config)

**PyQt6 Classes:**
- `QWidget` (TrashIcon container)
- `QIcon.fromTheme("user-trash")` / `QIcon.fromTheme("user-trash-full")`
- `QDesktopServices.openUrl(QUrl("trash:///"))` (open file manager)
- `QDrag`, `QMimeData` (drag-drop)

**Implementation Notes:**
```python
class TrashIcon(QWidget):
    def __init__(self, config: DockConfig):
        super().__init__()
        self.config = config
        self.icon_button = QPushButton()
        self.update_icon()
        self.icon_button.clicked.connect(self.open_trash)
        self.setAcceptDrops(True)
        
        # Watch trash directory for changes
        self.trash_watcher = QFileSystemWatcher()
        trash_path = Path.home() / ".local/share/Trash/files"
        trash_path.mkdir(parents=True, exist_ok=True)
        self.trash_watcher.addPath(str(trash_path))
        self.trash_watcher.directoryChanged.connect(self.update_icon)
    
    def update_icon(self):
        """Update icon based on trash state."""
        trash_path = Path.home() / ".local/share/Trash/files"
        is_empty = not any(trash_path.iterdir())
        icon_name = "user-trash" if is_empty else "user-trash-full"
        self.icon_button.setIcon(QIcon.fromTheme(icon_name))
    
    def open_trash(self):
        """Open file manager to trash."""
        QDesktopServices.openUrl(QUrl("trash:///"))
    
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() or event.mimeData().hasFormat("application/x-linxdock-reorder"):
            event.acceptProposedAction()
    
    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            # Move files to trash
            for url in event.mimeData().urls():
                self.move_to_trash(url.toLocalFile())
        elif event.mimeData().hasFormat("application/x-linxdock-reorder"):
            # Unpin app
            desktop_path = event.mimeData().data("application/x-linxdock-reorder").data().decode()
            self.parent().unpin_app(desktop_path)
```

---

### Feature 4: Drag-to-Reorder with Visual Feedback

**User Story:** As a user, I can drag pinned app icons to rearrange their order with smooth animation feedback.

**Acceptance Criteria:**
1. Click and drag on pinned icon (threshold: 5 pixels)
2. During drag, icon follows cursor
3. Other icons slide to make space at drop position
4. Visual insertion indicator (thin line or gap) shows drop position
5. Drop commits the reorder
6. New order saved to config.toml
7. Animation duration: 200ms with OutQuad easing

**Edge Cases:**
- Drag running app (not pinned) → no reorder (only pinned can reorder)
- Drag to trash → unpins instead of reorder
- Drag outside dock → cancels (icon snaps back)
- Drag to running section → cancels (can't mix pinned/running)
- Fast drag (< 100ms) → still works (no minimum time)

**Data Structure:** `config.pinned_apps: list[str]` (order matters)

**PyQt6 Classes:**
- `QDrag`, `QMimeData` (drag-drop)
- `QPropertyAnimation` (slide animation)
- `QPainter` (insertion indicator)

**Implementation Notes:**
```python
class AppIcon(QWidget):
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_start_pos = event.pos()
    
    def mouseMoveEvent(self, event):
        if not self.app_entry.is_pinned:
            return  # Only pinned icons can be dragged
        
        if not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        
        if (event.pos() - self.drag_start_pos).manhattanLength() < 5:
            return  # Threshold not met
        
        # Start drag
        drag = QDrag(self)
        mime_data = QMimeData()
        mime_data.setData("application/x-linxdock-reorder", 
                         self.app_entry.desktop_path.encode())
        drag.setMimeData(mime_data)
        drag.setPixmap(self.grab())  # Icon as drag pixmap
        drag.exec(Qt.DropAction.MoveAction)

class DockBar(QWidget):
    def dragMoveEvent(self, event):
        # Calculate drop position
        pos = event.position().toPoint()
        drop_index = self.get_drop_index(pos)
        
        # Show insertion indicator
        self.insertion_index = drop_index
        self.update()  # Trigger paintEvent
    
    def paintEvent(self, event):
        super().paintEvent(event)
        
        if self.insertion_index is not None:
            painter = QPainter(self)
            painter.setPen(QPen(QColor(255, 255, 255, 180), 2))
            
            # Draw vertical line at insertion position
            x = self.get_insertion_x(self.insertion_index)
            painter.drawLine(x, 0, x, self.height())
    
    def dropEvent(self, event):
        desktop_path = event.mimeData().data("application/x-linxdock-reorder").data().decode()
        
        # Find current and new index
        old_index = self.config.pinned_apps.index(desktop_path)
        new_index = self.get_drop_index(event.position().toPoint())
        
        if old_index == new_index:
            return
        
        # Reorder in config
        self.config.pinned_apps.insert(new_index, 
                                      self.config.pinned_apps.pop(old_index))
        save_config(self.config)
        
        # Animate icons sliding
        self.animate_reorder(old_index, new_index)
        
        self.insertion_index = None
        self.update()
```

---

### Feature 5: Right-Click Context Menus

**User Story:** As a user, I can right-click on app icons or empty dock areas to access context menus with relevant actions.

**Acceptance Criteria:**

**Icon Context Menu:**
1. Launch (if not running)
2. .desktop file Actions (e.g., "New Private Window")
3. Pin/Unpin toggle
4. Close Window / Close All Windows (if running)
5. Properties (show app info dialog)

**Empty Area Context Menu:**
1. Add Application...
2. Add Folder...
3. Add Separator
4. Preferences
5. About

**Edge Cases:**
- Right-click during zoom animation → pause zoom, show menu
- Right-click with modifier keys → standard behavior (no special handling)
- Menu positioning near screen edge → Qt handles automatically
- .desktop file has no Actions → skip Actions section
- Running app with 1 window → "Close Window" (singular)
- Running app with 3 windows → "Close All Windows (3)"

**Data Structure:** `app_entry.actions: dict[str, str]`

**PyQt6 Classes:**
- `QMenu` (context menu)
- `QAction` (menu items)
- `QIcon.fromTheme()` (menu icons)

**Implementation Notes:**
```python
def create_icon_context_menu(icon: AppIcon, parent: QWidget) -> QMenu:
    """Create context menu for app icon."""
    menu = QMenu(parent)
    app = icon.app_entry
    
    # Launch
    if not app.is_running:
        launch_action = menu.addAction(QIcon.fromTheme("system-run"), "Launch")
        launch_action.triggered.connect(icon.launch_app)
        menu.addSeparator()
    
    # Desktop actions
    for action_name, exec_cmd in app.actions.items():
        action = menu.addAction(action_name)
        action.triggered.connect(lambda checked, cmd=exec_cmd: 
                               subprocess.Popen(shlex.split(cmd)))
    
    if app.actions:
        menu.addSeparator()
    
    # Pin/Unpin
    pin_text = "Unpin from Dock" if app.is_pinned else "Pin to Dock"
    pin_icon = "list-remove" if app.is_pinned else "list-add"
    pin_action = menu.addAction(QIcon.fromTheme(pin_icon), pin_text)
    pin_action.triggered.connect(icon.toggle_pin)
    
    # Close windows
    if app.is_running:
        menu.addSeparator()
        window_count = len(app.window_ids)
        if window_count == 1:
            close_text = "Close Window"
        else:
            close_text = f"Close All Windows ({window_count})"
        close_action = menu.addAction(QIcon.fromTheme("window-close"), close_text)
        close_action.triggered.connect(icon.close_all_windows)
    
    # Properties
    menu.addSeparator()
    props_action = menu.addAction(QIcon.fromTheme("document-properties"), "Properties")
    props_action.triggered.connect(lambda: show_app_properties_dialog(app, parent))
    
    return menu

class AppIcon(QWidget):
    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            menu = create_icon_context_menu(self, self)
            menu.exec(event.globalPosition().toPoint())
```

---

### Feature 6: Preferences Dialog

**User Story:** As a user, I can customize the dock's appearance and behavior through a preferences dialog.

**Acceptance Criteria:**
1. Open via right-click dock → Preferences
2. Three tabs: Appearance, Behavior, Advanced
3. Most changes apply immediately (live preview)
4. Some changes require restart (noted with warning label)
5. OK saves and closes, Cancel discards, Apply saves without closing

**Appearance Tab:**
- Icon Size: 32-128 (slider + spinbox)
- Transparency: 0-100% (slider + label)
- Position: Bottom / Left / Right (combobox)
- Background Color: color picker button
- Border Radius: 0-32 (spinbox)
- Icon Spacing: 0-20 (spinbox)

**Behavior Tab:**
- Auto-hide: checkbox
- Auto-hide Delay: 0-5000ms (spinbox, enabled when auto-hide checked)
- Zoom Effect: checkbox
- Zoom Factor: 1.25-1.75 (double spinbox, enabled when zoom checked)
- Zoom Range: 1-5 (spinbox, enabled when zoom checked)
- Click to Minimize: checkbox
- Bounce on Launch: checkbox
- Bounce on Notify: checkbox
- Show Labels: checkbox
- Label Font Size: 8-24 (spinbox, enabled when show labels checked)

**Advanced Tab:**
- Multi-monitor: All / Primary / Monitor 1,2,3... (combobox)
- Workspace Awareness: checkbox
- Right-click Raises: checkbox
- Warning label: "Changes in this tab require restart"

**Edge Cases:**
- Apply with invalid values → validation error dialog
- Cancel after Apply → only uncommitted changes discarded
- Change position → dock moves immediately
- Change icon size → all icons resize with animation
- Open preferences twice → raise existing dialog (singleton)

**Data Structure:** `DockConfig` dataclass

**PyQt6 Classes:**
- `QDialog` (modal dialog)
- `QTabWidget` (tabs)
- `QFormLayout` (form layout)
- `QSlider`, `QSpinBox`, `QDoubleSpinBox`, `QCheckBox`, `QComboBox`
- `QColorDialog` (color picker)
- `QDialogButtonBox` (OK/Cancel/Apply)

**Implementation Notes:**
See PREFERENCES_SPEC.md for complete implementation.

---

### Feature 7: Folder Support

**User Story:** As a user, I can group related applications in folders to save dock space.

**Acceptance Criteria:**
1. Folder appears as single icon in dock
2. Click folder opens popup grid (3-4 columns)
3. Popup shows folder contents as app icons
4. Click app in folder launches it and closes popup
5. Folders defined in config.toml under [pinned.folders]
6. Folder icon: generic "folder" or first app's icon (configurable)

**Edge Cases:**
- Empty folder → show placeholder "Drag apps here"
- Folder with 1 app → show normally (no minimum)
- Folder with 50 apps → scrollable popup (max visible: 20)
- Drag app from folder to dock → removes from folder
- Drag app to trash inside folder popup → unpins from folder
- Click outside popup → closes popup
- Folder name conflict → append number (e.g., "Games 2")

**Data Structure:** `config.pinned_folders: dict[str, list[str]]`

**PyQt6 Classes:**
- `QWidget` (FolderIcon, FolderPopup)
- `QGridLayout` (app grid)
- `QScrollArea` (if many apps)
- `Qt.WindowType.Popup` (popup window type)

**Implementation Notes:**
```python
class FolderIcon(QWidget):
    def __init__(self, name: str, children: list[str], config: DockConfig):
        super().__init__()
        self.name = name
        self.children = children  # list of .desktop paths
        self.config = config
        self.popup = None
        
        self.icon_button = QPushButton()
        self.icon_button.setIcon(QIcon.fromTheme("folder"))
        self.icon_button.clicked.connect(self.toggle_popup)
    
    def toggle_popup(self):
        if self.popup and self.popup.isVisible():
            self.popup.close()
        else:
            self.show_popup()
    
    def show_popup(self):
        # Parse children .desktop files
        apps = [parse_desktop_file(path) for path in self.children]
        apps = [app for app in apps if app]  # Filter None
        
        # Create popup
        self.popup = FolderPopup(self, apps, self.config)
        
        # Position above/beside icon
        icon_rect = self.geometry()
        popup_x = icon_rect.x()
        popup_y = icon_rect.y() - self.popup.height() - 10
        
        # Adjust if off-screen
        screen = self.screen().geometry()
        if popup_y < 0:
            popup_y = icon_rect.bottom() + 10  # Below instead
        
        self.popup.move(self.mapToGlobal(QPoint(popup_x, popup_y)))
        self.popup.show()

class FolderPopup(QWidget):
    def __init__(self, parent, apps: list[AppEntry], config: DockConfig):
        super().__init__(parent, Qt.WindowType.Popup)
        self.apps = apps
        self.config = config
        
        layout = QGridLayout(self)
        layout.setSpacing(8)
        
        # Add app icons in grid (4 columns)
        for i, app in enumerate(apps):
            icon = AppIcon(app, config)
            icon.clicked.connect(self.close)  # Close on launch
            row = i // 4
            col = i % 4
            layout.addWidget(icon, row, col)
        
        self.setStyleSheet("""
            QWidget {
                background-color: rgba(30, 30, 46, 240);
                border-radius: 12px;
                border: 1px solid rgba(255, 255, 255, 50);
                padding: 12px;
            }
        """)
```

---

### Feature 8-20: Additional Features

Due to length constraints, the remaining features (Badge Notifications, Progress Indicators, Bounce Animations, Window Preview, Drag Files to Icons, Minimize-to-Icon Animation, Auto-Hide, Multi-Monitor Support, Workspace Awareness, App Grouping, Separators, Quick Actions) follow similar specification patterns:

Each includes:
- User Story
- Acceptance Criteria (5-10 items)
- Edge Cases (5-10 scenarios)
- Data Structure
- PyQt6 Classes
- Implementation Notes with code snippets

For complete specifications of all 20 features, refer to the implementation during each phase of IMPLEMENTATION_PLAN.md.

---

## Validation Rules

Configuration validation constraints:

| Key | Type | Min | Max | Allowed Values | Default | Error Message |
|-----|------|-----|-----|----------------|---------|---------------|
| `position` | str | - | - | bottom, left, right | bottom | "Invalid position. Must be bottom, left, or right." |
| `icon_size` | int | 32 | 128 | - | 48 | "Icon size must be between 32 and 128 pixels." |
| `auto_hide_delay_ms` | int | 0 | 5000 | - | 300 | "Auto-hide delay must be between 0 and 5000 milliseconds." |
| `transparency` | float | 0.0 | 1.0 | - | 0.85 | "Transparency must be between 0.0 and 1.0." |
| `zoom_factor` | float | 1.25 | 1.75 | - | 1.5 | "Zoom factor must be between 1.25 and 1.75." |
| `zoom_range` | int | 1 | 5 | - | 3 | "Zoom range must be between 1 and 5." |
| `border_radius` | int | 5 | 50 | - | 16 | "Border radius must be between 5 and 50 pixels." |
| `icon_spacing` | int | 0 | 20 | - | 6 | "Icon spacing must be between 0 and 20 pixels." |
| `label_font_size` | int | 8 | 24 | - | 11 | "Label font size must be between 8 and 24 pixels." |
| `padding` | int | 0 | 32 | - | 8 | "Padding must be between 0 and 32 pixels." |
| `background_color` | str | - | - | Valid hex color | #1e1e2e | "Invalid hex color format. Use #RRGGBB." |

---

This specification provides the foundation for implementing all linxdock features with clear requirements and validation rules.
