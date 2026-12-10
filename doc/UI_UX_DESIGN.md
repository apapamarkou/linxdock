# linxdock UI/UX Design

> See also: [Architecture — Component Hierarchy](ARCHITECTURE.md#component-hierarchy) · [Architecture — animations.py](ARCHITECTURE.md#animationspy) · [README](../README.md)

This document provides detailed UI/UX specifications including ASCII mockups, widget hierarchies, style sheets, animations, and interaction patterns.

## Table of Contents

1. [ASCII Mockups](#ascii-mockups)
2. [PyQt6 Widget Hierarchy](#pyqt6-widget-hierarchy)
3. [QSS Style Sheets](#qss-style-sheets)
4. [Animation Specifications](#animation-specifications)
5. [Icon Zoom Mathematics](#icon-zoom-mathematics)
6. [Interaction State Diagrams](#interaction-state-diagrams)
7. [Accessibility](#accessibility)

## ASCII Mockups

### Bottom Dock (Default Position)

```
Screen Bottom Edge
═════════════════════════════════════════════════════════════════════════════
                                                                              
                                                                              
        ╔══════════════════════════════════════════════════════════╗         
        ║  🔵  🟠  🟢  🟡  │  🔴  🟣  │  📁  │  🗑️                ║         
        ║  FF  CH  VS  TM     SL  DC    Dev    Trash              ║         
        ║  ●   ●   ●            ●                                 ║         
        ╚══════════════════════════════════════════════════════════╝         
         Pinned Apps      Running   Folder  Trash                            
         (with running    (unpinned)                                         
          indicators)                                                        
                                                                              
Legend:
- 🔵 🟠 🟢 🟡 = Pinned app icons (Firefox, Chrome, VS Code, Terminal)
- ● = Running indicator dot (small circle below icon)
- 🔴 🟣 = Running apps not pinned (Slack, Discord)
- │ = Separator (thin vertical line)
- 📁 = Folder icon
- 🗑️ = Trash icon (always at far right)
```

### Bottom Dock with Zoom Effect

```
                            Cursor Position
                                   ↓
        ╔══════════════════════════════════════════════════════════╗         
        ║  🔵  🟠   🟢🟢🟢   🟡  │  🔴  🟣  │  📁  │  🗑️         ║         
        ║  FF  CH    VS     TM     SL  DC    Dev    Trash         ║         
        ║  ●   ●     ●                 ●                           ║         
        ╚══════════════════════════════════════════════════════════╝         
              ↑      ↑↑↑     ↑                                               
            small  LARGE   small                                             
           (scale  (scale  (scale                                            
            1.2)    1.5)    1.2)                                             
                                                                              
Zoom curve: Gaussian distribution centered on cursor                         
```

### Left Dock (Vertical Orientation)

```
Screen Left Edge
║
║ ╔════╗
║ ║ 🔵 ║ ← Firefox (pinned, running)
║ ║ ●  ║
║ ╠════╣
║ ║ 🟠 ║ ← Chrome (pinned, running)
║ ║ ●  ║
║ ╠════╣
║ ║ 🟢 ║ ← VS Code (pinned, running)
║ ║ ●  ║
║ ╠════╣
║ ║    ║ ← Separator
║ ╠════╣
║ ║ 🔴 ║ ← Slack (running, not pinned)
║ ║ ●  ║
║ ╠════╣
║ ║    ║ ← Separator
║ ╠════╣
║ ║ 📁 ║ ← Folder
║ ╠════╣
║ ║    ║ ← Separator
║ ╠════╣
║ ║ 🗑️ ║ ← Trash (always at bottom)
║ ╚════╝
║

Same logic as bottom dock, but vertical layout (QVBoxLayout)
```

### Right Dock (Vertical Orientation)

```
                                                    Screen Right Edge
                                                                     ║
                                                            ╔════╗  ║
                                                   Firefox→ ║ 🔵 ║  ║
                                            (pinned, run)   ║ ●  ║  ║
                                                            ╠════╣  ║
                                                    Chrome→ ║ 🟠 ║  ║
                                                            ║ ●  ║  ║
                                                            ╠════╣  ║
                                                   VS Code→ ║ 🟢 ║  ║
                                                            ║ ●  ║  ║
                                                            ╠════╣  ║
                                                 Separator→ ║    ║  ║
                                                            ╠════╣  ║
                                                     Slack→ ║ 🔴 ║  ║
                                                            ║ ●  ║  ║
                                                            ╠════╣  ║
                                                 Separator→ ║    ║  ║
                                                            ╠════╣  ║
                                                    Folder→ ║ 📁 ║  ║
                                                            ╠════╣  ║
                                                 Separator→ ║    ║  ║
                                                            ╠════╣  ║
                                                     Trash→ ║ 🗑️ ║  ║
                                                            ╚════╝  ║

Same as left dock, mirrored to right edge
```

### Context Menu on Icon

```
        🔵
        FF    ┌─────────────────────────┐
        ●     │ Launch                  │  (if not running)
              │ ─────────────────────── │
              │ New Window         Ctrl+N│  ← .desktop Actions
              │ New Private Window      │
              │ ─────────────────────── │
              │ ⊟ Unpin from Dock       │  (or "Pin to Dock" if not pinned)
              │ ─────────────────────── │
              │ × Close All Windows (3) │  (if running)
              │ ─────────────────────── │
              │ ⚙ Properties            │
              └─────────────────────────┘

Right-click on app icon shows context menu with:
- Launch (if not running)
- .desktop Actions (if any)
- Pin/Unpin toggle
- Close windows (if running)
- Properties dialog
```

### Context Menu on Empty Dock Area

```
                              ┌─────────────────────┐
                              │ ➕ Add Application...│
                              │ 📁 Add Folder...    │
                              │ │  Add Separator    │
                              │ ───────────────────  │
                              │ ⚙  Preferences      │
                              │ ───────────────────  │
                              │ ℹ  About linxdock   │
                              └─────────────────────┘

Right-click on empty area shows dock management menu
```

### Folder Popup (Opened)

```
        📁  ← Folder icon in dock
        Dev
        
            ╔══════════════════════════════╗
            ║  🟢   🔴   🟣   🟡          ║  ← Row 1
            ║  VS   Git  Pst  Term        ║
            ║                              ║
            ║  🔵   🟠   ⚪   ⚪          ║  ← Row 2
            ║  Doc  Gik  SQL  Mongo       ║
            ╚══════════════════════════════╝
              ↑
              Grid of app icons (3-4 columns)
              Click to launch, closes popup

Popup appears above (bottom dock) or beside (left/right dock) the folder icon
Rounded corners, semi-transparent background
```

### Preferences Dialog (Tabbed)

```
╔═══════════════════════════════════════════════════════════════════════╗
║ linxdock Preferences                                            ×     ║
╠═══════════════════════════════════════════════════════════════════════╣
║ ┌─────────────┬──────────┬──────────┐                                ║
║ │ Appearance  │ Behavior │ Advanced │                                ║
║ ├─────────────┴──────────┴──────────┴──────────────────────────────┐ ║
║ │                                                                    │ ║
║ │  Icon Size:        [━━━━━○━━━━━] [48] px                        │ ║
║ │                     ↑ slider      ↑ spinbox (linked)             │ ║
║ │                                                                    │ ║
║ │  Transparency:     [━━━━━━━○━━━] 85%                            │ ║
║ │                                                                    │ ║
║ │  Position:         [Bottom ▼]                                     │ ║
║ │                                                                    │ ║
║ │  Background Color: [████]  ← Click to change                     │ ║
║ │                                                                    │ ║
║ │  Border Radius:    [16] px                                        │ ║
║ │                                                                    │ ║
║ │  Icon Spacing:     [6] px                                         │ ║
║ │                                                                    │ ║
║ └────────────────────────────────────────────────────────────────────┘ ║
║                                                                         ║
║                                     ┌────┐ ┌────────┐ ┌───────┐       ║
║                                     │ OK │ │ Cancel │ │ Apply │       ║
║                                     └────┘ └────────┘ └───────┘       ║
╚═══════════════════════════════════════════════════════════════════════╝

Three tabs: Appearance, Behavior, Advanced
Most settings apply immediately (live preview)
OK saves & closes, Cancel discards, Apply saves without closing
```

### Badge and Progress Indicators

```
  ⭕ 5    ← Badge: red circle with white number (top-right corner)
  🦊
Firefox
 ████▒▒▒  ← Progress bar: 2px height, 60% filled (bottom edge)

Both indicators can be shown simultaneously:
- Badge for notification count
- Progress bar for download/upload progress
```

### Drag Reorder (Visual Feedback)

```
Before drag:
╔════════════════════════════════╗
║  🔵  🟠  🟢  🟡  │  🗑️        ║
║  FF  CH  VS  TM     Trash     ║
╚════════════════════════════════╝

During drag (dragging Chrome between VS Code and Terminal):
╔════════════════════════════════╗
║  🔵  🟢  │  🟡  │  🗑️        ║  ← Thin vertical line shows drop position
║  FF  VS     TM     Trash      ║
╚════════════════════════════════╝
        ↑
     🟠  ← Icon follows cursor
     CH

After drop:
╔════════════════════════════════╗
║  🔵  🟢  🟠  🟡  │  🗑️        ║  ← Icons animate to new positions
║  FF  VS  CH  TM     Trash     ║
╚════════════════════════════════╝
```

### Minimize-to-Icon Animation

```
Step 1: Window at original position
┌──────────────────────────┐
│ Firefox                 ×│
│                          │
│  Webpage content here    │
│                          │
└──────────────────────────┘

Step 2: Window shrinks toward dock icon (animated path)
              ↘
                ↘
                  ↘
                    ╔════════════════════════╗
                    ║  🔵  🟠  🟢          ║
                    ║  FF  CH  VS          ║
                    ╚════════════════════════╝
                        ↑
Step 3: Window disappears, running dot remains

Animation: 300ms, OutQuad easing, follows bezier curve from window to icon
```

## PyQt6 Widget Hierarchy

Complete widget tree with all classes:

```
QApplication
│
└── DockWindow (QMainWindow)
    │   - Window flags: FramelessWindowHint, WindowStaysOnTopHint, Tool
    │   - Attributes: WA_TranslucentBackground, WA_NoSystemBackground
    │   - Geometry: Positioned at screen edge, size based on config
    │
    ├── DockBar (QWidget, central widget)
    │   │   - Object name: "DockBar"
    │   │   - Accept drops: True
    │   │   - Track mouse: True (for zoom effect)
    │   │
    │   └── QBoxLayout (QHBoxLayout for bottom, QVBoxLayout for left/right)
    │       │
    │       ├── PinnedSection (QWidget)
    │       │   │   - Container for pinned icons
    │       │   │
    │       │   └── QBoxLayout
    │       │       └── AppIcon* (multiple instances)
    │       │           │   - Object name: "AppIcon"
    │       │           │   - Size: config.icon_size × config.icon_size
    │       │           │   - Accept drops: True (files)
    │       │           │   - Tooltip: app.name
    │       │           │
    │       │           ├── QVBoxLayout
    │       │           │   │
    │       │           │   ├── BadgeLabel (QLabel, overlaid via absolute positioning)
    │       │           │   │   - Object name: "BadgeLabel"
    │       │           │   │   - Geometry: Top-right corner, 18×18 px
    │       │           │   │   - Text: Badge count or "!"
    │       │           │   │   - Hidden when count = 0
    │       │           │   │
    │       │           │   ├── IconButton (QPushButton)
    │       │           │   │   - Object name: "IconButton"
    │       │           │   │   - Icon: QIcon (from theme or file)
    │       │           │   │   - Flat: True
    │       │           │   │   - Size: config.icon_size
    │       │           │   │
    │       │           │   └── AppLabel (QLabel, optional)
    │       │           │       - Object name: "AppLabel"
    │       │           │       - Text: app.name (truncated)
    │       │           │       - Visible: config.show_labels
    │       │           │       - Font size: config.label_font_size
    │       │           │
    │       │           └── Custom paintEvent draws:
    │       │               - RunningDot: 4px circle below icon (if is_running)
    │       │               - ProgressBar: 2px bar at bottom (if progress >= 0)
    │       │
    │       ├── SeparatorWidget (QFrame)
    │       │   - Object name: "Separator"
    │       │   - Frame shape: VLine (bottom) or HLine (left/right)
    │       │   - Line width: 1px
    │       │   - Color: rgba(255,255,255,50)
    │       │   - Margins: 8px
    │       │
    │       ├── RunningSection (QWidget)
    │       │   │   - Container for running but not pinned icons
    │       │   │
    │       │   └── QBoxLayout
    │       │       └── AppIcon* (dynamic, created/destroyed based on running apps)
    │       │
    │       ├── SeparatorWidget (before trash)
    │       │
    │       ├── FolderIcon (QWidget, subclass of AppIcon)
    │       │   │   - Object name: "FolderIcon"
    │       │   │   - Icon: "folder" or first child's icon
    │       │   │
    │       │   └── FolderPopup (QWidget, created on-demand)
    │       │       - Object name: "FolderPopup"
    │       │       - Window flags: Popup
    │       │       - Attributes: WA_TranslucentBackground
    │       │       - Positioned above/beside folder icon
    │       │       │
    │       │       └── QGridLayout
    │       │           └── AppIcon* (folder contents, 3-4 columns)
    │       │
    │       ├── QSpacerItem (stretch, pushes trash to end)
    │       │
    │       └── TrashIcon (QWidget)
    │           - Object name: "TrashIcon"
    │           - Icon: "user-trash" or "user-trash-full"
    │           - Accept drops: True (files and apps to unpin)
    │           - Tooltip: "Trash"
    │
    ├── WindowPreviewTooltip (QWidget, created on-demand, cached)
    │   - Object name: "WindowPreviewTooltip"
    │   - Window flags: ToolTip, FramelessWindowHint
    │   - Attributes: WA_TranslucentBackground
    │   │
    │   └── QVBoxLayout
    │       ├── ThumbnailLabel (QLabel)
    │       │   - Pixmap: Captured window thumbnail
    │       │   - Scaled to max 300×200 px
    │       │
    │       └── TitleLabel (QLabel)
    │           - Object name: "WindowPreviewTitle"
    │           - Text: Window title
    │           - Alignment: Center
    │
    └── PreferencesDialog (QDialog, modal, created on-demand)
        - Object name: "PreferencesDialog"
        - Modal: True
        - Size: 500×400 px
        │
        └── QVBoxLayout
            │
            ├── QTabWidget
            │   │
            │   ├── AppearanceTab (QWidget)
            │   │   │
            │   │   └── QFormLayout
            │   │       ├── Icon Size row (QSlider + QSpinBox)
            │   │       ├── Transparency row (QSlider + QLabel)
            │   │       ├── Position row (QComboBox)
            │   │       ├── Background Color row (QPushButton)
            │   │       ├── Border Radius row (QSpinBox)
            │   │       └── Icon Spacing row (QSpinBox)
            │   │
            │   ├── BehaviorTab (QWidget)
            │   │   │
            │   │   └── QFormLayout
            │   │       ├── Auto-hide row (QCheckBox)
            │   │       ├── Auto-hide Delay row (QSpinBox)
            │   │       ├── Zoom Enabled row (QCheckBox)
            │   │       ├── Zoom Factor row (QDoubleSpinBox)
            │   │       ├── Zoom Range row (QSpinBox)
            │   │       ├── Click to Minimize row (QCheckBox)
            │   │       ├── Bounce on Launch row (QCheckBox)
            │   │       ├── Bounce on Notify row (QCheckBox)
            │   │       ├── Show Labels row (QCheckBox)
            │   │       └── Label Font Size row (QSpinBox)
            │   │
            │   └── AdvancedTab (QWidget)
            │       │
            │       └── QFormLayout
            │           ├── Restart Notice (QLabel)
            │           ├── Multi-monitor row (QComboBox)
            │           ├── Workspace Awareness row (QCheckBox)
            │           └── Right-click Raises row (QCheckBox)
            │
            └── QDialogButtonBox (OK, Cancel, Apply)
                - Standard buttons: Ok, Cancel, Apply
```

## QSS Style Sheets

Complete style sheet with all visual elements:

```css
/* ============================================================================
   linxdock Qt Style Sheet (QSS)
   Generated dynamically from DockConfig in dock_window.py
   ============================================================================ */

/* Main Dock Bar */
QWidget#DockBar {
    background-color: rgba(30, 30, 46, {transparency_int});  /* {transparency_int} = opacity * 255 */
    border-radius: {border_radius}px;
    border: 1px solid rgba(255, 255, 255, 30);
    padding: {padding}px;
}

/* App Icon Button */
QPushButton#IconButton {
    background-color: transparent;
    border: none;
    border-radius: 8px;
    padding: {icon_padding}px;
}

QPushButton#IconButton:hover {
    background-color: rgba(255, 255, 255, 20);  /* Subtle glow */
}

QPushButton#IconButton:pressed {
    background-color: rgba(255, 255, 255, 40);
}

/* Badge Label */
QLabel#BadgeLabel {
    background-color: #f38ba8;  /* Catppuccin pink */
    color: white;
    border-radius: 9px;  /* Circular: 18px height / 2 */
    min-width: 18px;
    min-height: 18px;
    max-width: 32px;  /* For 2-digit numbers */
    max-height: 18px;
    font-size: 10px;
    font-weight: bold;
    font-family: "Sans Serif";
    padding: 0px 3px;
    qproperty-alignment: AlignCenter;
}

/* App Label (below icon, optional) */
QLabel#AppLabel {
    color: rgba(255, 255, 255, 200);
    font-size: {label_font_size}px;
    font-family: "Sans Serif";
    background-color: transparent;
    padding: 2px 4px;
    qproperty-alignment: AlignCenter;
}

/* Separator */
QFrame#Separator {
    background-color: rgba(255, 255, 255, 50);
}

QFrame#Separator[orientation="vertical"] {
    max-width: 1px;
    min-width: 1px;
    margin: 8px 4px;
}

QFrame#Separator[orientation="horizontal"] {
    max-height: 1px;
    min-height: 1px;
    margin: 4px 8px;
}

/* Folder Popup */
QWidget#FolderPopup {
    background-color: rgba(30, 30, 46, 240);
    border-radius: 12px;
    border: 1px solid rgba(255, 255, 255, 50);
    padding: 12px;
}

/* Window Preview Tooltip */
QWidget#WindowPreviewTooltip {
    background-color: rgba(0, 0, 0, 220);
    border-radius: 8px;
    border: 1px solid rgba(255, 255, 255, 80);
    padding: 8px;
}

QLabel#WindowPreviewTitle {
    color: white;
    font-size: 11px;
    font-weight: bold;
    font-family: "Sans Serif";
    background-color: transparent;
    padding: 4px 8px;
    qproperty-alignment: AlignCenter;
}

/* Preferences Dialog */
QDialog#PreferencesDialog {
    background-color: #1e1e2e;  /* Catppuccin base */
}

QTabWidget::pane {
    border: 1px solid rgba(255, 255, 255, 30);
    border-radius: 4px;
    background-color: #313244;  /* Catppuccin surface0 */
}

QTabBar::tab {
    background-color: #313244;
    color: #cdd6f4;  /* Catppuccin text */
    padding: 8px 16px;
    border: 1px solid rgba(255, 255, 255, 20);
    border-bottom: none;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    margin-right: 2px;
}

QTabBar::tab:selected {
    background-color: #45475a;  /* Catppuccin surface1 */
    color: white;
}

QTabBar::tab:hover:!selected {
    background-color: #3a3c4e;
}

/* Form Labels */
QLabel {
    color: #cdd6f4;
    font-size: 11px;
}

/* Sliders */
QSlider::groove:horizontal {
    background: #45475a;
    height: 6px;
    border-radius: 3px;
}

QSlider::handle:horizontal {
    background: #89b4fa;  /* Catppuccin blue */
    width: 16px;
    height: 16px;
    margin: -5px 0;
    border-radius: 8px;
}

QSlider::handle:horizontal:hover {
    background: #a6c8ff;
}

/* Spin Boxes */
QSpinBox, QDoubleSpinBox {
    background-color: #313244;
    color: #cdd6f4;
    border: 1px solid #45475a;
    border-radius: 4px;
    padding: 4px 8px;
}

QSpinBox::up-button, QDoubleSpinBox::up-button {
    background-color: #45475a;
    border: none;
    border-top-right-radius: 4px;
    width: 16px;
}

QSpinBox::down-button, QDoubleSpinBox::down-button {
    background-color: #45475a;
    border: none;
    border-bottom-right-radius: 4px;
    width: 16px;
}

/* Combo Boxes */
QComboBox {
    background-color: #313244;
    color: #cdd6f4;
    border: 1px solid #45475a;
    border-radius: 4px;
    padding: 4px 8px;
}

QComboBox::drop-down {
    border: none;
    width: 20px;
}

QComboBox::down-arrow {
    image: url(:/icons/down-arrow.png);  /* Or use built-in */
    width: 12px;
    height: 12px;
}

QComboBox QAbstractItemView {
    background-color: #313244;
    color: #cdd6f4;
    selection-background-color: #45475a;
    border: 1px solid #45475a;
}

/* Check Boxes */
QCheckBox {
    color: #cdd6f4;
    spacing: 8px;
}

QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border: 2px solid #45475a;
    border-radius: 4px;
    background-color: #313244;
}

QCheckBox::indicator:checked {
    background-color: #89b4fa;
    border-color: #89b4fa;
    image: url(:/icons/check.png);  /* Or use "✓" text */
}

/* Push Buttons */
QPushButton {
    background-color: #45475a;
    color: #cdd6f4;
    border: 1px solid #585b70;
    border-radius: 4px;
    padding: 6px 16px;
    font-size: 11px;
}

QPushButton:hover {
    background-color: #585b70;
}

QPushButton:pressed {
    background-color: #313244;
}

QPushButton:default {
    background-color: #89b4fa;  /* Primary button */
    color: white;
    border-color: #89b4fa;
}

QPushButton:default:hover {
    background-color: #a6c8ff;
}

/* Dialog Button Box */
QDialogButtonBox {
    button-layout: 0;  /* Platform default */
}

/* Context Menu */
QMenu {
    background-color: #313244;
    color: #cdd6f4;
    border: 1px solid #45475a;
    border-radius: 4px;
    padding: 4px;
}

QMenu::item {
    padding: 6px 24px 6px 32px;  /* Space for icon */
    border-radius: 2px;
}

QMenu::item:selected {
    background-color: #45475a;
}

QMenu::separator {
    height: 1px;
    background-color: #45475a;
    margin: 4px 8px;
}

QMenu::icon {
    padding-left: 8px;
}

/* Scroll Bars (for folder popups with many apps) */
QScrollBar:vertical {
    background: #313244;
    width: 12px;
    border-radius: 6px;
}

QScrollBar::handle:vertical {
    background: #45475a;
    min-height: 20px;
    border-radius: 6px;
}

QScrollBar::handle:vertical:hover {
    background: #585b70;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;  /* Hide arrows */
}
```

## Animation Specifications

### 1. Launch Bounce Animation

**Trigger:** App launches OR D-Bus BounceApp() called  
**Duration:** 650ms total (3 bounces)  
**Property:** `pos` (Y coordinate)  
**Easing:** OutCubic (up), InCubic (down)

**Sequence:**
1. Bounce 1: Move up 20px (200ms OutCubic), down (200ms InCubic)
2. Bounce 2: Move up 13px (150ms OutCubic), down (150ms InCubic) — 66% amplitude
3. Bounce 3: Move up 7px (100ms OutCubic), down (100ms InCubic) — 33% amplitude

**Code:**
```python
def create_bounce_animation(widget: QWidget, height: int = 20) -> QSequentialAnimationGroup:
    group = QSequentialAnimationGroup()
    original_pos = widget.pos()
    
    for i, amplitude in enumerate([1.0, 0.66, 0.33]):
        bounce_height = int(height * amplitude)
        duration = 200 - (i * 50)  # 200ms, 150ms, 100ms
        
        # Up
        up_anim = QPropertyAnimation(widget, b"pos")
        up_anim.setDuration(duration)
        up_anim.setStartValue(original_pos)
        up_anim.setEndValue(QPoint(original_pos.x(), original_pos.y() - bounce_height))
        up_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        
        # Down
        down_anim = QPropertyAnimation(widget, b"pos")
        down_anim.setDuration(duration)
        down_anim.setStartValue(QPoint(original_pos.x(), original_pos.y() - bounce_height))
        down_anim.setEndValue(original_pos)
        down_anim.setEasingCurve(QEasingCurve.Type.InCubic)
        
        group.addAnimation(up_anim)
        group.addAnimation(down_anim)
    
    return group
```

### 2. Hover Zoom Animation

**Trigger:** Mouse enters dock area  
**Duration:** 150ms (zoom in), 100ms (zoom out)  
**Property:** `geometry` (size and position)  
**Easing:** OutCubic (zoom in), InCubic (zoom out)

**Behavior:**
- Icon under cursor scales to `zoom_factor` (default 1.5×)
- Adjacent icons scale on a Gaussian curve (see Icon Zoom Mathematics)
- Animation updates on every mouse move (smooth follow)

**Code:**
```python
def set_zoom_scale(self, scale: float):
    if self.zoom_animation:
        self.zoom_animation.stop()
    
    current_size = self.size()
    target_size = int(self.base_size * scale)
    
    # Calculate new geometry (centered growth)
    current_rect = self.geometry()
    new_rect = QRect(
        current_rect.x() - (target_size - current_size.width()) // 2,
        current_rect.y() - (target_size - current_size.height()) // 2,
        target_size,
        target_size
    )
    
    self.zoom_animation = QPropertyAnimation(self, b"geometry")
    self.zoom_animation.setDuration(150 if scale > 1.0 else 100)
    self.zoom_animation.setStartValue(current_rect)
    self.zoom_animation.setEndValue(new_rect)
    self.zoom_animation.setEasingCurve(
        QEasingCurve.Type.OutCubic if scale > 1.0 else QEasingCurve.Type.InCubic
    )
    self.zoom_animation.start()
```

### 3. Drag Reorder Slide Animation

**Trigger:** Icon dropped at new position during drag-reorder  
**Duration:** 200ms  
**Property:** `geometry` (position)  
**Easing:** OutQuad

**Behavior:**
- All icons between old and new position slide to make space
- Smooth, synchronized animation
- Insertion indicator fades out as icons move

**Code:**
```python
def animate_reorder(self, old_index: int, new_index: int):
    animations = QParallelAnimationGroup()
    
    # Determine which icons need to move
    if old_index < new_index:
        # Moving right: shift icons left
        for i in range(old_index + 1, new_index + 1):
            icon = self.pinned_icons[i]
            current_pos = icon.pos()
            new_pos = QPoint(current_pos.x() - icon.width() - self.spacing, current_pos.y())
            
            anim = QPropertyAnimation(icon, b"pos")
            anim.setDuration(200)
            anim.setStartValue(current_pos)
            anim.setEndValue(new_pos)
            anim.setEasingCurve(QEasingCurve.Type.OutQuad)
            animations.addAnimation(anim)
    else:
        # Moving left: shift icons right
        for i in range(new_index, old_index):
            icon = self.pinned_icons[i]
            current_pos = icon.pos()
            new_pos = QPoint(current_pos.x() + icon.width() + self.spacing, current_pos.y())
            
            anim = QPropertyAnimation(icon, b"pos")
            anim.setDuration(200)
            anim.setStartValue(current_pos)
            anim.setEndValue(new_pos)
            anim.setEasingCurve(QEasingCurve.Type.OutQuad)
            animations.addAnimation(anim)
    
    animations.start()
```

### 4. Auto-Hide Slide Animation

**Trigger:** Mouse leaves dock (after delay) OR dock restored from hidden  
**Duration:** 300ms (hide), 200ms (show)  
**Property:** `pos` (slide off-screen)  
**Easing:** InQuad (hide), OutQuad (show)

**Behavior:**
- Bottom dock: slides down off-screen
- Left dock: slides left off-screen
- Right dock: slides right off-screen
- Small edge remains visible (1-2px) for activation

### 5. Badge Appear Animation

**Trigger:** Badge count changes from 0 to > 0  
**Duration:** 150ms  
**Property:** Custom `badge_scale` property (0.0 to 1.0)  
**Easing:** OutBack (slight overshoot for "pop" effect)

**Code:**
```python
class BadgeLabel(QLabel):
    def __init__(self, parent):
        super().__init__(parent)
        self._badge_scale = 0.0
    
    def get_badge_scale(self):
        return self._badge_scale
    
    def set_badge_scale(self, scale: float):
        self._badge_scale = scale
        self.update()  # Trigger paintEvent
    
    badge_scale = pyqtProperty(float, get_badge_scale, set_badge_scale)
    
    def paintEvent(self, event):
        if self._badge_scale == 0.0:
            return  # Hidden
        
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Apply scale transform
        painter.translate(self.rect().center())
        painter.scale(self._badge_scale, self._badge_scale)
        painter.translate(-self.rect().center())
        
        # Draw badge (delegated to QSS)
        super().paintEvent(event)
    
    def show_animated(self):
        self.anim = QPropertyAnimation(self, b"badge_scale")
        self.anim.setDuration(150)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setEasingCurve(QEasingCurve.Type.OutBack)
        self.anim.start()
```

### 6. Folder Popup Appear Animation

**Trigger:** Folder icon clicked  
**Duration:** 180ms  
**Property:** `windowOpacity` (0.0 to 1.0) and custom `popup_scale` (0.8 to 1.0)  
**Easing:** OutCubic

**Behavior:**
- Popup fades in from 0% to 100% opacity
- Popup scales from 80% to 100% (centered growth)
- Combined effect: "zoom fade-in"

### 7. Minimize-to-Icon Animation

**Trigger:** Window minimized (detected by TaskManager)  
**Duration:** 300ms  
**Property:** Window geometry (external X11 window)  
**Easing:** OutQuad

**Behavior:**
- Window geometry animates from current position/size to icon position
- Uses X11 window manipulation (not Qt animation)
- Bezier curve path from window center to icon center

**Note:** This requires X11 Composite extension and window manager cooperation. May not work on all systems.

## Icon Zoom Mathematics

The zoom effect uses a **Gaussian distribution** to create smooth, natural-looking magnification.

### Zoom Scale Formula

```python
import math

def compute_zoom_scale(
    cursor_x: float,      # Cursor X position in dock coordinates
    icon_center_x: float, # Icon center X position in dock coordinates
    icon_spacing: float,  # Distance between icon centers
    zoom_factor: float,   # Maximum zoom (e.g., 1.5 for 150%)
    zoom_range: int       # Number of icons affected on each side
) -> float:
    """
    Calculate zoom scale for an icon based on cursor position.
    
    Returns: Scale factor from 1.0 (normal) to zoom_factor (maximum)
    """
    # Distance from cursor to icon center, normalized by spacing
    distance = abs(cursor_x - icon_center_x) / icon_spacing
    
    # Outside zoom range: no zoom
    if distance > zoom_range:
        return 1.0
    
    # Gaussian curve: e^(-0.5 * distance^2)
    # This creates a smooth bell curve centered on the cursor
    gaussian = math.exp(-0.5 * (distance ** 2))
    
    # Scale from 1.0 to zoom_factor
    scale = 1.0 + (zoom_factor - 1.0) * gaussian
    
    return scale
```

### Visual Representation

```
Zoom Factor = 1.5, Zoom Range = 3

Cursor Position: ↓

Icon:   A    B    C    D    E    F    G
Scale: 1.0  1.2  1.4  1.5  1.4  1.2  1.0
       │    │    │    │    │    │    │
       └────┴────┴────┴────┴────┴────┘
                 Gaussian Curve
                 
Distance from cursor (in icon spacing units):
A: 3.0 → out of range → scale = 1.0
B: 2.0 → gaussian ≈ 0.37 → scale ≈ 1.2
C: 1.0 → gaussian ≈ 0.88 → scale ≈ 1.4
D: 0.0 → gaussian = 1.0 → scale = 1.5 (maximum)
E: 1.0 → gaussian ≈ 0.88 → scale ≈ 1.4
F: 2.0 → gaussian ≈ 0.37 → scale ≈ 1.2
G: 3.0 → out of range → scale = 1.0
```

### Implementation in DockBar

```python
class DockBar(QWidget):
    def mouseMoveEvent(self, event):
        if not self.config.zoom_enabled:
            return
        
        cursor_x = event.position().x()
        
        # Update zoom for all pinned icons
        for icon in self.pinned_icons:
            icon_center_x = icon.geometry().center().x()
            scale = compute_zoom_scale(
                cursor_x,
                icon_center_x,
                self.config.icon_size + self.config.appearance.icon_spacing,
                self.config.zoom_factor,
                self.config.zoom_range
            )
            icon.set_zoom_scale(scale)
    
    def leaveEvent(self, event):
        # Reset all icons to normal size
        for icon in self.pinned_icons:
            icon.set_zoom_scale(1.0)
```

## Interaction State Diagrams

### Auto-Hide State Machine

```
                    ┌─────────────┐
                    │   VISIBLE   │  (Dock fully shown)
                    └─────────────┘
                           │
              Mouse leaves dock area
                           ↓
                  ┌──────────────────┐
                  │  HIDING_TIMER    │  (Wait auto_hide_delay_ms)
                  └──────────────────┘
                    ↓               ↑
         Timer expires      Mouse re-enters
                    ↓               │
                  ┌─────────┐       │
                  │ HIDING  │───────┘  (Abort animation)
                  └─────────┘
                       │
           Animation completes
                       ↓
                   ┌────────┐
                   │ HIDDEN │  (Only edge visible)
                   └────────┘
                       │
           Mouse touches screen edge
                       ↓
                  ┌──────────┐
                  │ SHOWING  │  (Slide in animation)
                  └──────────┘
                       │
           Animation completes
                       ↓
                  ┌──────────┐
                  │ VISIBLE  │
                  └──────────┘
```

**Implementation:**
```python
from enum import Enum, auto

class AutoHideState(Enum):
    VISIBLE = auto()
    HIDING_TIMER = auto()
    HIDING = auto()
    HIDDEN = auto()
    SHOWING = auto()

class DockWindow(QMainWindow):
    def __init__(self, config: DockConfig):
        super().__init__()
        self.auto_hide_state = AutoHideState.VISIBLE
        self.hide_timer = QTimer()
        self.hide_timer.timeout.connect(self.start_hide_animation)
        self.hide_animation = None
    
    def leaveEvent(self, event):
        if not self.config.auto_hide:
            return
        
        if self.auto_hide_state == AutoHideState.VISIBLE:
            self.auto_hide_state = AutoHideState.HIDING_TIMER
            self.hide_timer.start(self.config.auto_hide_delay_ms)
    
    def enterEvent(self, event):
        if self.auto_hide_state == AutoHideState.HIDING_TIMER:
            self.hide_timer.stop()
            self.auto_hide_state = AutoHideState.VISIBLE
        elif self.auto_hide_state == AutoHideState.HIDDEN:
            self.start_show_animation()
    
    def start_hide_animation(self):
        self.auto_hide_state = AutoHideState.HIDING
        # ... (animation code)
        # On animation finished: self.auto_hide_state = AutoHideState.HIDDEN
```

### Drag-Drop State Machine

```
       ┌──────┐
       │ IDLE │  (No drag operation)
       └──────┘
           │
  Mouse press + move > threshold
           ↓
     ┌──────────┐
     │ DRAGGING │  (Icon follows cursor)
     └──────────┘
        ↓    ↓
     Drop  Cancel
        ↓      ↓
  ┌────────┐  ┌──────┐
  │ COMMIT │  │ IDLE │
  └────────┘  └──────┘
       │
  Reorder + Save
       ↓
  ┌──────┐
  │ IDLE │
  └──────┘
```

## Accessibility

linxdock is designed to be accessible to users with disabilities.

### Screen Reader Support

**QAccessibleInterface implementation:**
```python
from PyQt6.QtCore import QAccessible

class AppIcon(QWidget):
    def __init__(self, app: AppEntry, config: DockConfig):
        super().__init__()
        self.app_entry = app
        
        # Set accessible properties
        self.setAccessibleName(app.name)
        self.setAccessibleDescription(f"{app.name} application icon")
        
        if app.is_running:
            self.setAccessibleDescription(f"{app.name} - Running")
        
        if app.badge_count > 0:
            self.setAccessibleDescription(
                f"{app.name} - {app.badge_count} notifications"
            )
```

**Announcements for state changes:**
```python
def set_badge_count(self, count: int):
    self.badge_count = count
    self.badge_label.setText(str(count) if count > 0 else "")
    
    # Announce to screen reader
    if count > 0:
        QAccessible.updateAccessibility(
            QAccessibleEvent(self, QAccessible.Event.NameChanged)
        )
```

### Keyboard Navigation

**Tab Order:**
- Tab: Move to next icon
- Shift+Tab: Move to previous icon
- Enter/Space: Launch application
- Menu key: Open context menu
- Arrow keys: Move between icons (alternative to Tab)

**Implementation:**
```python
class AppIcon(QWidget):
    def __init__(self, app: AppEntry, config: DockConfig):
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setTabOrder(self, next_icon)  # Set tab order
    
    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Space):
            self.launch_app()
        elif event.key() == Qt.Key.Key_Menu:
            self.show_context_menu()
        elif event.key() == Qt.Key.Key_Left:
            self.focusPreviousChild()
        elif event.key() == Qt.Key.Key_Right:
            self.focusNextChild()
        else:
            super().keyPressEvent(event)
    
    def focusInEvent(self, event):
        super().focusInEvent(event)
        # Visual focus indicator
        self.setStyleSheet("QPushButton#IconButton { border: 2px solid #89b4fa; }")
    
    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.setStyleSheet("")  # Clear focus indicator
```

### Tooltips

All interactive elements have tooltips:
```python
self.icon_button.setToolTip(f"{app.name}\n{app.exec_cmd}")
self.trash_icon.setToolTip("Trash")
```

### High Contrast Theme Support

Dock respects system color scheme:
```python
def get_stylesheet(config: DockConfig) -> str:
    # Detect high contrast mode
    palette = QApplication.palette()
    if palette.color(QPalette.ColorRole.Window).lightness() > 128:
        # Light theme
        text_color = "#000000"
        bg_color = "#f0f0f0"
    else:
        # Dark theme (default)
        text_color = "#ffffff"
        bg_color = "#1e1e2e"
    
    return f"""
    QWidget#DockBar {{
        background-color: {bg_color};
        color: {text_color};
        ...
    }}
    """
```

---

This UI/UX design document provides complete visual specifications for implementing linxdock's interface with PyQt6.
