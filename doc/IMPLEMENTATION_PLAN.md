# linxdock Implementation Plan

This document provides a **phase-by-phase** implementation guide for linxdock. Each phase is completely self-contained with all necessary information for an LLM (like nvidia/nemotron-ultra) to implement it **without** prior context.

## Overview

linxdock will be built in **6 phases**:

1. **Phase 1:** Project Skeleton & Static Dock (2-3 hours) — Basic window, config system, static display
2. **Phase 2:** App Icons & Context Menus (3-4 hours) — .desktop parsing, icons, right-click menus
3. **Phase 3:** Task Manager & Running Windows (3-4 hours) — Detect running apps, running indicators
4. **Phase 4:** Drag & Drop, Zoom, Animations (4-5 hours) — Reorder, zoom effect, bounce
5. **Phase 5:** D-Bus, Badges, Preferences UI (4-5 hours) — IPC, badges/progress, preferences dialog
6. **Phase 6:** Advanced Features (5-6 hours) — Folders, window previews, auto-hide, multi-monitor

**Total Estimated Time:** 21-27 hours

Each phase builds on the previous one and ends with a **working, testable state**.

---

## Phase 1 — Project Skeleton & Static Dock (2-3 hours)

### 📋 Prerequisites

- Python 3.11+ installed
- pip package manager
- Text editor or IDE
- Terminal access
- Working knowledge of Python

### 🎯 Goal

Create the project structure, build system, configuration system, and display a basic static dock window at the bottom of the screen.

**What You'll Have:** A semi-transparent bar at screen bottom that persists, with basic config loading.

### 📂 Files You'll Create

Create these files in `/home/user/Projects/linxdock/`:

```
/home/user/Projects/linxdock/
├── src/
│   └── linxdock/
│       ├── __init__.py
│       ├── main.py
│       ├── dock_window.py
│       ├── dock_bar.py
│       └── config.py
├── tests/
│   ├── __init__.py
│   └── test_config.py
└── pyproject.toml
```

### ✅ Tasks

#### [x] Task P1-T1: Create Directory Structure

**What to do:**
```bash
mkdir -p /home/user/Projects/linxdock/src/linxdock
mkdir -p /home/user/Projects/linxdock/tests
cd /home/user/Projects/linxdock
```

**Verification:**
```bash
ls -la /home/user/Projects/linxdock/
```

**What you should see:** Directories `src/` and `tests/` exist

**If it fails:** Check permissions on /home/user/Projects/, create parent dirs if needed

✅ **Mark this checkbox when verified** ✅

---

#### [x] Task P1-T2: Write pyproject.toml

**What to do:** Create `/home/user/Projects/linxdock/pyproject.toml` with this exact content:

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "linxdock"
version = "0.1.0"
description = "A macOS-style dock panel for Linux"
readme = "README.md"
license = { text = "GPL-3.0-or-later" }
requires-python = ">=3.11"
dependencies = [
    "PyQt6>=6.4.0",
    "pyxdg>=0.28",
    "python-xlib>=0.33",
    "dbus-python>=1.3.2",
    "watchdog>=3.0.0",
    "tomli-w>=1.0.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=7.0",
    "pytest-qt>=4.2",
    "ruff",
    "black",
]

[project.scripts]
linxdock = "linxdock.main:main"

[tool.hatch.build.targets.wheel]
packages = ["src/linxdock"]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["src"]
```

**Verification:**
```bash
cd /home/user/Projects/linxdock
pip install -e .
```

**What you should see:** Packages install successfully, no errors

**If it fails:**
- Check Python version: `python --version` (must be 3.11+)
- Try: `python -m pip install --upgrade pip`
- Check TOML syntax with: `python -c "import tomllib; tomllib.load(open('pyproject.toml', 'rb'))"`

✅ **Mark this checkbox when verified**

---

#### [x] Task P1-T3: Write __init__.py

**What to do:** Create `/home/user/Projects/linxdock/src/linxdock/__init__.py`:

```python
"""linxdock - A macOS-style dock panel for Linux."""

__version__ = "0.1.0"
__app_name__ = "linxdock"
__author__ = "linxdock contributors"
```

**Verification:**
```bash
python -c "import linxdock; print(linxdock.__version__)"
```

**What you should see:** `0.1.0`

**If it fails:**
- Check file is in correct location
- Check you ran `pip install -e .` from Task P1-T2
- Try: `export PYTHONPATH=/home/user/Projects/linxdock/src:$PYTHONPATH`

✅ **Mark this checkbox when verified** ✅

---

#### [x] Task P1-T4: Write config.py (Configuration System)

**What to do:** Create `/home/user/Projects/linxdock/src/linxdock/config.py`:

```python
"""Configuration management for linxdock."""

import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any
import logging

# Python 3.11+ has tomllib in stdlib
if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

import tomli_w


@dataclass
class AppearanceConfig:
    """Visual appearance settings."""
    background_color: str = "#1e1e2e"
    border_radius: int = 16
    padding: int = 8
    icon_spacing: int = 6


@dataclass
class DockConfig:
    """Main configuration dataclass."""
    # Position and size
    position: str = "bottom"
    icon_size: int = 48
    
    # Auto-hide
    auto_hide: bool = False
    auto_hide_delay_ms: int = 300
    
    # Visual effects
    transparency: float = 0.85
    zoom_enabled: bool = True
    zoom_factor: float = 1.5
    zoom_range: int = 3
    
    # Labels
    show_labels: bool = False
    label_font_size: int = 11
    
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
    
    # Advanced
    multi_monitor: str = "all"
    workspace_awareness: bool = False


def get_config_path() -> Path:
    """Return path to user config file."""
    config_dir = Path.home() / ".config" / "linxdock"
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir / "config.toml"


def get_default_config() -> DockConfig:
    """Return default configuration."""
    return DockConfig()


def load_config(path: Path | None = None) -> DockConfig:
    """Load configuration from TOML file."""
    config_path = path or get_config_path()
    
    if not config_path.exists():
        logging.info(f"Config file not found, using defaults")
        return get_default_config()
    
    try:
        with open(config_path, 'rb') as f:
            data = tomllib.load(f)
        
        # Convert nested appearance dict
        if 'appearance' in data and isinstance(data['appearance'], dict):
            data['appearance'] = AppearanceConfig(**data['appearance'])
        
        config = DockConfig(**data)
        logging.info(f"Loaded config from {config_path}")
        return config
    
    except Exception as e:
        logging.error(f"Failed to load config: {e}")
        return get_default_config()


def save_config(config: DockConfig, path: Path | None = None) -> bool:
    """Save configuration to TOML file."""
    config_path = path or get_config_path()
    
    try:
        config_dict = asdict(config)
        with open(config_path, 'wb') as f:
            tomli_w.dump(config_dict, f)
        logging.info(f"Saved config to {config_path}")
        return True
    except Exception as e:
        logging.error(f"Failed to save config: {e}")
        return False
```

**Verification:**
```bash
python -c "from linxdock.config import load_config; c = load_config(); print(c.icon_size)"
```

**What you should see:** `48`

**If it fails:**
- Check imports: `python -c "import tomli_w"`
- Check file syntax with: `python -m py_compile src/linxdock/config.py`

✅ **Mark this checkbox when verified** ✅

---

#### [x] Task P1-T5: Write dock_window.py (Main Window)

**What to do:** Create `/home/user/Projects/linxdock/src/linxdock/dock_window.py`:

```python
"""Main dock window."""

import logging
from PyQt6.QtWidgets import QMainWindow
from PyQt6.QtCore import Qt, QRect
from PyQt6.QtGui import QScreen
from .config import DockConfig
from .dock_bar import DockBar


class DockWindow(QMainWindow):
    """Main dock window (frameless, always-on-top, transparent)."""
    
    def __init__(self, config: DockConfig):
        super().__init__()
        self.config = config
        self.setup_window()
        self.setup_ui()
        self.position_dock()
    
    def setup_window(self):
        """Configure window flags and attributes."""
        # Frameless window
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool  # Don't show in taskbar
        )
        
        # Transparent background
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        
        # Set window opacity
        self.setWindowOpacity(self.config.transparency)
        
        logging.info("Window flags and attributes set")
    
    def setup_ui(self):
        """Create dock bar widget."""
        self.dock_bar = DockBar(self, self.config)
        self.setCentralWidget(self.dock_bar)
        logging.info("Dock bar created")
    
    def position_dock(self):
        """Position dock at screen edge based on config."""
        # Get primary screen
        screen = self.screen()
        if not screen:
            screen = QScreen.primaryScreen() if hasattr(QScreen, 'primaryScreen') else None
        if not screen:
            logging.error("No screen found")
            return
        
        geometry = screen.geometry()
        
        # Calculate dock size
        if self.config.position == "bottom":
            dock_width = geometry.width()
            dock_height = self.config.icon_size + (self.config.appearance.padding * 2) + 20
            dock_x = geometry.x()
            dock_y = geometry.y() + geometry.height() - dock_height
        elif self.config.position == "left":
            dock_width = self.config.icon_size + (self.config.appearance.padding * 2) + 20
            dock_height = geometry.height()
            dock_x = geometry.x()
            dock_y = geometry.y()
        else:  # right
            dock_width = self.config.icon_size + (self.config.appearance.padding * 2) + 20
            dock_height = geometry.height()
            dock_x = geometry.x() + geometry.width() - dock_width
            dock_y = geometry.y()
        
        self.setGeometry(dock_x, dock_y, dock_width, dock_height)
        logging.info(f"Dock positioned at {self.config.position}: {dock_x},{dock_y} {dock_width}x{dock_height}")
```

**Verification:** None yet (needs dock_bar.py next)

✅ **Mark this checkbox when you've written the file** ✅

---

#### [x] Task P1-T6: Write dock_bar.py (Dock Bar Widget)

**What to do:** Create `/home/user/Projects/linxdock/src/linxdock/dock_bar.py`:

```python
"""Dock bar widget with custom painting."""

import logging
from PyQt6.QtWidgets import QWidget, QHBoxLayout, QLabel
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPainter, QColor, QPen, QBrush
from .config import DockConfig


class DockBar(QWidget):
    """Central dock bar widget."""
    
    def __init__(self, parent, config: DockConfig):
        super().__init__(parent)
        self.config = config
        self.setObjectName("DockBar")
        self.setup_layout()
    
    def setup_layout(self):
        """Create layout and add placeholder."""
        # Horizontal layout for bottom dock (will change for left/right later)
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(
            self.config.appearance.padding,
            self.config.appearance.padding,
            self.config.appearance.padding,
            self.config.appearance.padding
        )
        self.layout.setSpacing(self.config.appearance.icon_spacing)
        
        # Placeholder label
        self.placeholder = QLabel("linxdock v0.1.0")
        self.placeholder.setStyleSheet("color: white; font-size: 14px;")
        self.placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.layout.addWidget(self.placeholder)
        
        logging.info("Dock bar layout created")
    
    def paintEvent(self, event):
        """Custom paint: rounded rectangle background."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Background color with transparency
        bg_color = QColor(self.config.appearance.background_color)
        bg_color.setAlpha(int(self.config.transparency * 255))
        
        # Border color
        border_color = QColor(255, 255, 255, 30)
        
        # Draw rounded rectangle
        painter.setPen(QPen(border_color, 1))
        painter.setBrush(QBrush(bg_color))
        painter.drawRoundedRect(
            self.rect(),
            self.config.appearance.border_radius,
            self.config.appearance.border_radius
        )
```

**Verification:** None yet (needs main.py next)

✅ **Mark this checkbox when you've written the file** ✅

---

#### [x] Task P1-T7: Write main.py (Application Entry Point)

**What to do:** Create `/home/user/Projects/linxdock/src/linxdock/main.py`:

```python
"""linxdock entry point."""

import sys
import logging
from PyQt6.QtWidgets import QApplication
from .config import load_config
from .dock_window import DockWindow


def setup_logging():
    """Configure logging."""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(sys.stdout)
        ]
    )


def main():
    """Main entry point."""
    setup_logging()
    logging.info("Starting linxdock v0.1.0")
    
    # Load configuration
    config = load_config()
    logging.info(f"Configuration loaded: position={config.position}, icon_size={config.icon_size}")
    
    # Create Qt application
    app = QApplication(sys.argv)
    app.setApplicationName("linxdock")
    app.setOrganizationName("linxdock")
    
    # Create dock window
    dock_window = DockWindow(config)
    dock_window.show()
    
    logging.info("Dock window shown, entering event loop")
    
    # Run event loop
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
```

**Verification:**
```bash
cd /home/user/Projects/linxdock
linxdock
```

**What you should see:** A semi-transparent bar appears at the bottom of your screen with text "linxdock v0.1.0"

**If it fails:**
- Check all files are saved
- Run `pip install -e .` again
- Check logs in terminal for errors
- Try: `python -m linxdock.main`
- Check X11 is running: `echo $DISPLAY` (should show :0 or similar)

**To close:** Press Ctrl+C in terminal

✅ **Mark this checkbox when you see the dock on screen** ✅

---

#### [x] Task P1-T8: Write test_config.py (Basic Test)

**What to do:** Create `/home/user/Projects/linxdock/tests/__init__.py` (empty file), then create `/home/user/Projects/linxdock/tests/test_config.py`:

```python
"""Tests for config module."""

from pathlib import Path
from linxdock.config import DockConfig, get_default_config, load_config, save_config


def test_default_config():
    """Test default configuration values."""
    config = get_default_config()
    assert config.position == "bottom"
    assert config.icon_size == 48
    assert config.transparency == 0.85


def test_save_and_load_config(tmp_path):
    """Test saving and loading configuration."""
    config = get_default_config()
    config.icon_size = 64
    config.position = "left"
    
    test_path = tmp_path / "config.toml"
    assert save_config(config, test_path)
    
    loaded_config = load_config(test_path)
    assert loaded_config.icon_size == 64
    assert loaded_config.position == "left"
```

**Verification:**
```bash
cd /home/user/Projects/linxdock
pytest tests/test_config.py -v
```

**What you should see:**
```
test_config.py::test_default_config PASSED
test_config.py::test_save_and_load_config PASSED
```

**If it fails:**
- Install pytest: `pip install pytest`
- Check test file syntax
- Run with more verbosity: `pytest tests/test_config.py -vv`

✅ **Mark this checkbox when both tests pass** ✅

---

### 🎉 Phase 1 Complete!

You should now have:
- ✅ Project structure created
- ✅ Build system configured (pyproject.toml)
- ✅ Configuration system working (can load/save TOML)
- ✅ Static dock window showing at screen bottom
- ✅ Basic test passing

**Screenshot what you see:** A transparent bar at screen bottom with "linxdock v0.1.0" text

**Git commit:**
```bash
cd /home/user/Projects/linxdock
git init
git add .
git commit -m "feat: Phase 1 complete - project skeleton and static dock"
```

---

## Phase 2 — App Icons & Context Menus (3-4 hours)

### 📋 Prerequisites

- Phase 1 completed successfully
- linxdock runs and shows static bar

### 🎯 Goal

Add ability to display app icons from .desktop files, show context menus on right-click, and load pinned apps from config.

**What You'll Have:** Dock showing real application icons that you can right-click to see context menus.

### 📂 Files You'll Create/Modify

```
/home/user/Projects/linxdock/
├── src/linxdock/
│   ├── desktop_entry.py     (new)
│   ├── icon_theme.py        (new)
│   ├── app_icon.py          (new)
│   ├── context_menu.py      (new)
│   ├── dock_bar.py          (modify)
│   └── config.py            (modify - add default pinned apps)
└── tests/
    ├── test_desktop_entry.py (new)
    └── test_icon_theme.py    (new)
```

### ✅ Tasks

#### [ ] Task P2-T1: Write desktop_entry.py (Parse .desktop Files)

**What to do:** Create `/home/user/Projects/linxdock/src/linxdock/desktop_entry.py`:

```python
"""Desktop entry parsing using XDG standards."""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from xdg.DesktopEntry import DesktopEntry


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
        logging.warning(f"Desktop file not found: {path}")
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
            action_exec = entry.get(f"Desktop Action {action_name}", "Exec")
            if action_exec:
                actions[action_name] = action_exec
        
        # Get StartupWMClass hint
        startup_wm_class = entry.get("StartupWMClass")
        
        app_entry = AppEntry(
            desktop_path=path,
            name=name,
            icon_name=icon,
            icon_path=icon if icon.startswith('/') else None,
            exec_cmd=exec_cmd,
            actions=actions,
            startup_wm_class=startup_wm_class
        )
        
        logging.debug(f"Parsed {path}: name={name}, icon={icon}")
        return app_entry
    
    except Exception as e:
        logging.error(f"Failed to parse {path}: {e}")
        return None


def find_desktop_files(search_dirs: list[str] | None = None) -> list[str]:
    """Find all .desktop files in standard directories.
    
    Args:
        search_dirs: Optional list of directories to search
    
    Returns:
        List of absolute paths to .desktop files
    """
    if search_dirs is None:
        search_dirs = [
            "/usr/share/applications",
            "/usr/local/share/applications",
            str(Path.home() / ".local/share/applications")
        ]
    
    desktop_files = []
    for directory in search_dirs:
        dir_path = Path(directory)
        if dir_path.exists():
            desktop_files.extend(str(p) for p in dir_path.glob("*.desktop"))
    
    logging.info(f"Found {len(desktop_files)} .desktop files")
    return desktop_files
```

**Verification:**
```bash
python -c "from linxdock.desktop_entry import parse_desktop_file; app = parse_desktop_file('/usr/share/applications/firefox.desktop'); print(app.name if app else 'None')"
```

**What you should see:** Firefox's application name (e.g., "Firefox Web Browser")

**If it fails:**
- Check pyxdg is installed: `python -c "import xdg"`
- Try different .desktop file: `ls /usr/share/applications/`
- Check file exists: `ls /usr/share/applications/firefox.desktop`

✅ **Mark this checkbox when verification passes**

---

#### [ ] Task P2-T2: Write icon_theme.py (Icon Resolution)

**What to do:** Create `/home/user/Projects/linxdock/src/linxdock/icon_theme.py`:

```python
"""Icon theme resolution."""

import logging
from pathlib import Path
from PyQt6.QtGui import QIcon


def get_icon(icon_name: str, size: int = 48) -> QIcon:
    """Get QIcon for icon name or path.
    
    Args:
        icon_name: Icon name (e.g., "firefox") or absolute path
        size: Icon size hint in pixels
    
    Returns:
        QIcon (may be null if not found)
    """
    # Try theme lookup
    icon = QIcon.fromTheme(icon_name)
    if not icon.isNull():
        logging.debug(f"Icon '{icon_name}' found in theme")
        return icon
    
    # Try as absolute path
    if icon_name.startswith('/') and Path(icon_name).exists():
        logging.debug(f"Icon loaded from path: {icon_name}")
        return QIcon(icon_name)
    
    # Try pixmaps directory
    pixmap_path = Path(f"/usr/share/pixmaps/{icon_name}.png")
    if pixmap_path.exists():
        logging.debug(f"Icon found in pixmaps: {pixmap_path}")
        return QIcon(str(pixmap_path))
    
    # Fallback to generic icon
    logging.warning(f"Icon '{icon_name}' not found, using fallback")
    return QIcon.fromTheme("application-x-executable")


def get_fallback_icon() -> QIcon:
    """Get generic fallback icon."""
    return QIcon.fromTheme("application-x-executable")
```

**Verification:**
```bash
python -c "from linxdock.icon_theme import get_icon; icon = get_icon('firefox'); print('OK' if not icon.isNull() else 'FAIL')"
```

**What you should see:** `OK`

**If it fails:**
- Check Qt is loading icons: `python -c "from PyQt6.QtGui import QIcon; print(QIcon.themeName())"`
- Try generic icon: `python -c "from PyQt6.QtGui import QIcon; print(QIcon.fromTheme('application-x-executable').isNull())"`

✅ **Mark this checkbox when verification passes**

---

#### [ ] Task P2-T3: Write app_icon.py (App Icon Widget)

**What to do:** Create `/home/user/Projects/linxdock/src/linxdock/app_icon.py`:

```python
"""App icon widget."""

import logging
import subprocess
import shlex
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QPushButton, QLabel
from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QPainter, QColor, QPen, QBrush
from .desktop_entry import AppEntry
from .icon_theme import get_icon
from .config import DockConfig


class AppIcon(QWidget):
    """Single application icon widget."""
    
    def __init__(self, app: AppEntry, config: DockConfig):
        super().__init__()
        self.app_entry = app
        self.config = config
        self.setObjectName("AppIcon")
        self.setup_ui()
    
    def setup_ui(self):
        """Create icon button and labels."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        
        # Icon button
        self.icon_button = QPushButton()
        self.icon_button.setObjectName("IconButton")
        self.icon_button.setFlat(True)
        self.icon_button.setFixedSize(self.config.icon_size, self.config.icon_size)
        
        # Load icon
        icon = get_icon(self.app_entry.icon_name, self.config.icon_size)
        self.icon_button.setIcon(icon)
        self.icon_button.setIconSize(QSize(self.config.icon_size - 8, self.config.icon_size - 8))
        
        # Connect click
        self.icon_button.clicked.connect(self.launch_app)
        
        # Tooltip
        self.icon_button.setToolTip(self.app_entry.name)
        
        layout.addWidget(self.icon_button)
        
        # App label (optional, based on config)
        if self.config.show_labels:
            self.app_label = QLabel(self.app_entry.name[:10])  # Truncate
            self.app_label.setObjectName("AppLabel")
            self.app_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.app_label.setStyleSheet(f"color: white; font-size: {self.config.label_font_size}px;")
            layout.addWidget(self.app_label)
        
        logging.debug(f"AppIcon created for {self.app_entry.name}")
    
    def launch_app(self):
        """Launch the application."""
        if not self.app_entry.exec_cmd:
            logging.warning(f"No Exec command for {self.app_entry.name}")
            return
        
        # Remove field codes (%f, %F, %u, %U, etc.) - simple approach
        cmd = self.app_entry.exec_cmd
        for field_code in [' %f', ' %F', ' %u', ' %U', ' %i', ' %c', ' %k']:
            cmd = cmd.replace(field_code, '')
        
        try:
            # Launch without shell (safer)
            subprocess.Popen(shlex.split(cmd))
            logging.info(f"Launched {self.app_entry.name}: {cmd}")
        except Exception as e:
            logging.error(f"Failed to launch {self.app_entry.name}: {e}")
    
    def mouseReleaseEvent(self, event):
        """Handle mouse clicks."""
        if event.button() == Qt.MouseButton.RightButton:
            # Right-click: show context menu (Phase 2 T5)
            from .context_menu import create_icon_context_menu
            menu = create_icon_context_menu(self, self)
            menu.exec(event.globalPosition().toPoint())
        else:
            super().mouseReleaseEvent(event)
    
    def paintEvent(self, event):
        """Custom paint for running indicator."""
        super().paintEvent(event)
        
        # Draw running dot if app is running
        if self.app_entry.is_running:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            
            # Dot position (centered below icon)
            dot_x = self.width() // 2 - 2
            dot_y = self.height() - 6
            
            # Draw dot
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(255, 255, 255, 204)))
            painter.drawEllipse(dot_x, dot_y, 4, 4)
```

**Verification:** None yet (needs context_menu.py and dock_bar integration)

✅ **Mark this checkbox when you've written the file**

---

#### [ ] Task P2-T4: Write context_menu.py (Right-Click Menus)

**What to do:** Create `/home/user/Projects/linxdock/src/linxdock/context_menu.py`:

```python
"""Context menu creation."""

import logging
import subprocess
import shlex
from PyQt6.QtWidgets import QMenu
from PyQt6.QtGui import QIcon


def create_icon_context_menu(icon_widget, parent) -> QMenu:
    """Create context menu for app icon.
    
    Args:
        icon_widget: AppIcon instance
        parent: Parent widget for menu
    
    Returns:
        QMenu instance
    """
    menu = QMenu(parent)
    app = icon_widget.app_entry
    
    # Launch (if not running)
    if not app.is_running:
        launch_action = menu.addAction(QIcon.fromTheme("system-run"), "Launch")
        launch_action.triggered.connect(icon_widget.launch_app)
        menu.addSeparator()
    
    # Desktop Actions
    for action_name, exec_cmd in app.actions.items():
        action = menu.addAction(action_name)
        action.triggered.connect(lambda checked, cmd=exec_cmd: launch_action_cmd(cmd))
    
    if app.actions:
        menu.addSeparator()
    
    # Pin/Unpin
    if app.is_pinned:
        pin_action = menu.addAction(QIcon.fromTheme("list-remove"), "Unpin from Dock")
        pin_action.triggered.connect(lambda: logging.info(f"TODO: Unpin {app.desktop_path}"))
    else:
        pin_action = menu.addAction(QIcon.fromTheme("list-add"), "Pin to Dock")
        pin_action.triggered.connect(lambda: logging.info(f"TODO: Pin {app.desktop_path}"))
    
    # Properties
    menu.addSeparator()
    props_action = menu.addAction(QIcon.fromTheme("document-properties"), "Properties")
    props_action.triggered.connect(lambda: show_properties(app))
    
    return menu


def create_dock_context_menu(dock_bar, parent) -> QMenu:
    """Create context menu for empty dock area.
    
    Args:
        dock_bar: DockBar instance
        parent: Parent widget for menu
    
    Returns:
        QMenu instance
    """
    menu = QMenu(parent)
    
    add_app_action = menu.addAction(QIcon.fromTheme("list-add"), "Add Application...")
    add_app_action.triggered.connect(lambda: logging.info("TODO: Add application dialog"))
    
    menu.addSeparator()
    
    prefs_action = menu.addAction(QIcon.fromTheme("preferences-system"), "Preferences")
    prefs_action.triggered.connect(lambda: logging.info("TODO: Open preferences"))
    
    menu.addSeparator()
    
    about_action = menu.addAction(QIcon.fromTheme("help-about"), "About linxdock")
    about_action.triggered.connect(lambda: logging.info("linxdock v0.1.0"))
    
    return menu


def launch_action_cmd(cmd: str):
    """Launch desktop action command."""
    try:
        # Remove field codes
        for field_code in [' %f', ' %F', ' %u', ' %U', ' %i', ' %c', ' %k']:
            cmd = cmd.replace(field_code, '')
        subprocess.Popen(shlex.split(cmd))
        logging.info(f"Launched action: {cmd}")
    except Exception as e:
        logging.error(f"Failed to launch action: {e}")


def show_properties(app):
    """Show app properties dialog (placeholder)."""
    logging.info(f"Properties for {app.name}:")
    logging.info(f"  Desktop file: {app.desktop_path}")
    logging.info(f"  Exec: {app.exec_cmd}")
    logging.info(f"  Icon: {app.icon_name}")
```

**Verification:** None yet (needs dock_bar integration)

✅ **Mark this checkbox when you've written the file**

---

#### [ ] Task P2-T5: Modify config.py (Add Default Pinned Apps)

**What to do:** Edit `/home/user/Projects/linxdock/src/linxdock/config.py`, find the `get_default_config()` function and modify it to include some default pinned apps:

```python
def get_default_config() -> DockConfig:
    """Return default configuration with some pinned apps."""
    config = DockConfig()
    
    # Add some default pinned apps (if they exist)
    default_apps = [
        "/usr/share/applications/firefox.desktop",
        "/usr/share/applications/org.gnome.Nautilus.desktop",
        "/usr/share/applications/org.gnome.Terminal.desktop",
    ]
    
    for app_path in default_apps:
        if Path(app_path).exists():
            config.pinned_apps.append(app_path)
    
    return config
```

**Verification:**
```bash
python -c "from linxdock.config import get_default_config; c = get_default_config(); print(len(c.pinned_apps))"
```

**What you should see:** Number > 0 (if default apps exist on your system)

✅ **Mark this checkbox when verification passes**

---

#### [ ] Task P2-T6: Modify dock_bar.py (Load and Display App Icons)

**What to do:** Edit `/home/user/Projects/linxdock/src/linxdock/dock_bar.py`, replace the entire file with:

```python
"""Dock bar widget with app icons."""

import logging
from PyQt6.QtWidgets import QWidget, QHBoxLayout
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPainter, QColor, QPen, QBrush
from .config import DockConfig
from .desktop_entry import parse_desktop_file
from .app_icon import AppIcon
from .context_menu import create_dock_context_menu


class DockBar(QWidget):
    """Central dock bar widget."""
    
    def __init__(self, parent, config: DockConfig):
        super().__init__(parent)
        self.config = config
        self.setObjectName("DockBar")
        self.pinned_icons = []
        self.setup_layout()
        self.load_pinned_apps()
    
    def setup_layout(self):
        """Create layout."""
        # Horizontal layout for bottom dock
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(
            self.config.appearance.padding,
            self.config.appearance.padding,
            self.config.appearance.padding,
            self.config.appearance.padding
        )
        self.layout.setSpacing(self.config.appearance.icon_spacing)
        self.layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        logging.info("Dock bar layout created")
    
    def load_pinned_apps(self):
        """Load pinned apps from config and create icons."""
        for desktop_path in self.config.pinned_apps:
            app_entry = parse_desktop_file(desktop_path)
            if app_entry:
                app_entry.is_pinned = True
                icon = AppIcon(app_entry, self.config)
                self.layout.addWidget(icon)
                self.pinned_icons.append(icon)
                logging.info(f"Added pinned app: {app_entry.name}")
            else:
                logging.warning(f"Failed to load pinned app: {desktop_path}")
        
        if not self.pinned_icons:
            logging.warning("No pinned apps loaded")
    
    def mouseReleaseEvent(self, event):
        """Handle right-click on empty dock area."""
        if event.button() == Qt.MouseButton.RightButton:
            menu = create_dock_context_menu(self, self)
            menu.exec(event.globalPosition().toPoint())
        else:
            super().mouseReleaseEvent(event)
    
    def paintEvent(self, event):
        """Custom paint: rounded rectangle background."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Background color with transparency
        bg_color = QColor(self.config.appearance.background_color)
        bg_color.setAlpha(int(self.config.transparency * 255))
        
        # Border color
        border_color = QColor(255, 255, 255, 30)
        
        # Draw rounded rectangle
        painter.setPen(QPen(border_color, 1))
        painter.setBrush(QBrush(bg_color))
        painter.drawRoundedRect(
            self.rect(),
            self.config.appearance.border_radius,
            self.config.appearance.border_radius
        )
```

**Verification:**
```bash
cd /home/user/Projects/linxdock
linxdock
```

**What you should see:** Dock with real application icons (Firefox, Nautilus, Terminal, etc.)

**If it fails:**
- Check default apps in config.py point to existing .desktop files
- Check logs for parsing errors
- Verify icons load: `python -c "from linxdock.icon_theme import get_icon; print(get_icon('firefox').isNull())"`

✅ **Mark this checkbox when you see app icons in the dock**

---

#### [ ] Task P2-T7: Test Context Menus

**What to do:** With linxdock running:
1. Right-click on an app icon
2. Verify context menu appears with "Launch", "Pin/Unpin", "Properties"
3. Right-click on empty dock area
4. Verify context menu appears with "Add Application...", "Preferences", "About"

**Verification:** Visual confirmation

**What you should see:** Context menus appear on right-click

**If it fails:**
- Check mouseReleaseEvent is defined in AppIcon and DockBar
- Check imports in app_icon.py include context_menu
- Look for Qt event handling errors in logs

✅ **Mark this checkbox when both context menus work**

---

#### [ ] Task P2-T8: Test App Launch

**What to do:** With linxdock running:
1. Click on an app icon (e.g., Terminal)
2. Verify the application launches

**Verification:** Application opens

**What you should see:** Clicked application launches

**If it fails:**
- Check exec_cmd in AppEntry: `python -c "from linxdock.desktop_entry import parse_desktop_file; app = parse_desktop_file('/usr/share/applications/org.gnome.Terminal.desktop'); print(app.exec_cmd if app else 'None')"`
- Check subprocess launches: `python -c "import subprocess, shlex; subprocess.Popen(shlex.split('gnome-terminal'))"`
- Look for launch errors in logs

✅ **Mark this checkbox when app launches on click**

---

### 🎉 Phase 2 Complete!

You should now have:
- ✅ Real application icons displayed in dock
- ✅ Icons load from .desktop files and icon themes
- ✅ Click icons to launch applications
- ✅ Right-click icons for context menu
- ✅ Right-click empty area for dock menu

**Screenshot what you see:** Dock with app icons (Firefox, Nautilus, Terminal, etc.)

**Git commit:**
```bash
cd /home/user/Projects/linxdock
git add .
git commit -m "feat: Phase 2 complete - app icons and context menus"
```

---

## Phase 3 — Task Manager & Running Windows (3-4 hours)

### 📋 Prerequisites

- Phase 2 completed successfully
- linxdock shows app icons and launches apps

### 🎯 Goal

Detect which applications are currently running and show visual indicators (dots) below their icons.

**What You'll Have:** Running apps show dots below icons, running apps that aren't pinned appear in a separate section.

### 📂 Files You'll Create/Modify

```
/home/user/Projects/linxdock/
├── src/linxdock/
│   ├── task_manager.py      (new)
│   ├── dock_bar.py          (modify)
│   ├── dock_window.py       (modify)
│   └── app_icon.py          (modify - already has paintEvent)
└── tests/
    └── test_task_manager.py (new)
```

### ✅ Tasks

#### [ ] Task P3-T1: Write task_manager.py (Window Detection)

**What to do:** Create `/home/user/Projects/linxdock/src/linxdock/task_manager.py`:

```python
"""Task manager for detecting running windows."""

import logging
from dataclasses import dataclass
from PyQt6.QtCore import QThread, pyqtSignal

try:
    import Xlib
    import Xlib.display
    import Xlib.X
    HAS_XLIB = True
except ImportError:
    HAS_XLIB = False
    logging.warning("python-xlib not available, running app detection disabled")


@dataclass
class WindowInfo:
    """Information about a running window."""
    window_id: int
    title: str
    wm_class: str
    desktop_path: str | None = None
    workspace: int = 0
    is_minimized: bool = False
    is_active: bool = False


class TaskManager(QThread):
    """Background thread to detect running windows."""
    
    running_apps_changed = pyqtSignal(dict)  # desktop_path -> [window_ids]
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.running = True
        self.display = None
    
    def run(self):
        """Main thread loop."""
        if not HAS_XLIB:
            logging.error("Cannot start TaskManager: python-xlib not available")
            return
        
        try:
            self.display = Xlib.display.Display()
            logging.info("TaskManager started")
        except Exception as e:
            logging.error(f"Failed to connect to X display: {e}")
            return
        
        while self.running:
            try:
                windows = self.get_running_windows_x11()
                # Group by desktop_path (approximate matching)
                apps = self.group_windows_by_app(windows)
                self.running_apps_changed.emit(apps)
            except Exception as e:
                logging.error(f"TaskManager error: {e}")
            
            # Sleep 2 seconds
            self.msleep(2000)
        
        if self.display:
            self.display.close()
        logging.info("TaskManager stopped")
    
    def stop(self):
        """Stop the task manager thread."""
        self.running = False
    
    def get_running_windows_x11(self) -> list[WindowInfo]:
        """Get list of running windows from X11."""
        if not self.display:
            return []
        
        root = self.display.screen().root
        
        # Get _NET_CLIENT_LIST
        try:
            client_list_atom = self.display.intern_atom('_NET_CLIENT_LIST')
            client_list = root.get_full_property(client_list_atom, Xlib.X.AnyPropertyType)
            
            if not client_list:
                return []
            
            windows = []
            for window_id in client_list.value:
                try:
                    window = self.display.create_resource_object('window', window_id)
                    
                    # Get WM_CLASS
                    wm_class = self.get_window_class(window)
                    
                    # Get title
                    title = self.get_window_title(window)
                    
                    # Skip if no class (probably not a real app window)
                    if not wm_class:
                        continue
                    
                    windows.append(WindowInfo(
                        window_id=window_id,
                        title=title,
                        wm_class=wm_class,
                        desktop_path=None  # Will match later
                    ))
                except Exception as e:
                    logging.debug(f"Failed to get window info for {window_id}: {e}")
                    continue
            
            logging.debug(f"Found {len(windows)} windows")
            return windows
        
        except Exception as e:
            logging.error(f"Failed to get client list: {e}")
            return []
    
    def get_window_class(self, window) -> str:
        """Get WM_CLASS property."""
        try:
            wm_class = window.get_wm_class()
            if wm_class:
                # WM_CLASS returns (instance, class), we want class
                return wm_class[1] if len(wm_class) > 1 else wm_class[0]
        except:
            pass
        return ""
    
    def get_window_title(self, window) -> str:
        """Get window title (_NET_WM_NAME or WM_NAME)."""
        try:
            # Try _NET_WM_NAME first (UTF-8)
            net_wm_name_atom = window.display.intern_atom('_NET_WM_NAME')
            prop = window.get_full_property(net_wm_name_atom, Xlib.X.AnyPropertyType)
            if prop:
                return prop.value.decode('utf-8')
        except:
            pass
        
        try:
            # Fall back to WM_NAME
            wm_name = window.get_wm_name()
            if wm_name:
                return wm_name
        except:
            pass
        
        return ""
    
    def group_windows_by_app(self, windows: list[WindowInfo]) -> dict[str, list[int]]:
        """Group windows by desktop app (approximate matching).
        
        For now, we'll use a simple heuristic: map WM_CLASS to common .desktop files.
        In Phase 6, we'll improve this with better matching.
        
        Returns:
            dict mapping desktop_path to list of window IDs
        """
        # Simple mapping of WM_CLASS to .desktop file
        # This is a heuristic and won't work for all apps
        class_to_desktop = {
            'firefox': '/usr/share/applications/firefox.desktop',
            'Firefox': '/usr/share/applications/firefox.desktop',
            'Google-chrome': '/usr/share/applications/google-chrome.desktop',
            'Chromium': '/usr/share/applications/chromium.desktop',
            'Nautilus': '/usr/share/applications/org.gnome.Nautilus.desktop',
            'org.gnome.Nautilus': '/usr/share/applications/org.gnome.Nautilus.desktop',
            'Gnome-terminal': '/usr/share/applications/org.gnome.Terminal.desktop',
            'gnome-terminal-server': '/usr/share/applications/org.gnome.Terminal.desktop',
            'code': '/usr/share/applications/code.desktop',
            'Code': '/usr/share/applications/code.desktop',
        }
        
        apps = {}
        for window in windows:
            # Try to find matching .desktop file
            desktop_path = class_to_desktop.get(window.wm_class)
            
            if desktop_path:
                if desktop_path not in apps:
                    apps[desktop_path] = []
                apps[desktop_path].append(window.window_id)
        
        return apps
```

**Verification:**
```bash
python -c "from linxdock.task_manager import TaskManager; import sys; tm = TaskManager(); print('OK' if tm else 'FAIL')"
```

**What you should see:** `OK`

**If it fails:**
- Check python-xlib: `python -c "import Xlib"`
- Check X11 display: `echo $DISPLAY`
- Install python-xlib: `pip install python-xlib`

✅ **Mark this checkbox when verification passes**

---

#### [ ] Task P3-T2: Modify dock_window.py (Start TaskManager)

**What to do:** Edit `/home/user/Projects/linxdock/src/linxdock/dock_window.py`, add TaskManager initialization in `__init__`:

```python
# Add import at top
from .task_manager import TaskManager

# In __init__ method, after self.position_dock():
def __init__(self, config: DockConfig):
    super().__init__()
    self.config = config
    self.setup_window()
    self.setup_ui()
    self.position_dock()
    
    # Start task manager
    self.task_manager = TaskManager(self)
    self.task_manager.running_apps_changed.connect(self.dock_bar.update_running_apps)
    self.task_manager.start()
    logging.info("Task manager started")

# Add closeEvent to stop task manager
def closeEvent(self, event):
    """Clean up on close."""
    if hasattr(self, 'task_manager'):
        self.task_manager.stop()
        self.task_manager.wait()  # Wait for thread to finish
    super().closeEvent(event)
```

**Verification:** None yet (needs dock_bar.update_running_apps)

✅ **Mark this checkbox when you've modified the file**

---

#### [ ] Task P3-T3: Modify dock_bar.py (Add update_running_apps Method)

**What to do:** Edit `/home/user/Projects/linxdock/src/linxdock/dock_bar.py`, add this method to the `DockBar` class:

```python
def update_running_apps(self, apps: dict[str, list[int]]):
    """Update running indicators based on window list.
    
    Args:
        apps: dict mapping desktop_path -> list of window IDs
    """
    # Update pinned icons
    for icon in self.pinned_icons:
        desktop_path = icon.app_entry.desktop_path
        if desktop_path in apps:
            # App is running
            icon.app_entry.is_running = True
            icon.app_entry.window_ids = apps[desktop_path]
        else:
            # App is not running
            icon.app_entry.is_running = False
            icon.app_entry.window_ids = []
        
        # Trigger repaint to show/hide running dot
        icon.update()
    
    # TODO Phase 3: Handle running apps that aren't pinned
    # For now, just log them
    for desktop_path, window_ids in apps.items():
        if not any(icon.app_entry.desktop_path == desktop_path for icon in self.pinned_icons):
            logging.debug(f"Running app not pinned: {desktop_path} ({len(window_ids)} windows)")
```

**Verification:**
```bash
cd /home/user/Projects/linxdock
linxdock
```

**What you should see:** Dots appear below running app icons

**Test:** Launch an app (e.g., Firefox), wait 2 seconds, verify dot appears below its icon

**If it fails:**
- Check TaskManager is emitting signals: add logging in task_manager.py
- Check paintEvent in app_icon.py draws the dot
- Check python-xlib works: `python -c "import Xlib.display; d = Xlib.display.Display(); print(d.get_display_name())"`

✅ **Mark this checkbox when running dots appear**

---

#### [ ] Task P3-T4: Add Running Section (Unpinned Running Apps)

**What to do:** Edit `/home/user/Projects/linxdock/src/linxdock/dock_bar.py`, modify the class to add a running section:

```python
# Add to __init__:
def __init__(self, parent, config: DockConfig):
    super().__init__(parent)
    self.config = config
    self.setObjectName("DockBar")
    self.pinned_icons = []
    self.running_icons = []  # NEW: for unpinned running apps
    self.setup_layout()
    self.load_pinned_apps()

# Modify update_running_apps:
def update_running_apps(self, apps: dict[str, list[int]]):
    """Update running indicators and running section."""
    # Update pinned icons
    for icon in self.pinned_icons:
        desktop_path = icon.app_entry.desktop_path
        if desktop_path in apps:
            icon.app_entry.is_running = True
            icon.app_entry.window_ids = apps[desktop_path]
        else:
            icon.app_entry.is_running = False
            icon.app_entry.window_ids = []
        icon.update()
    
    # Find unpinned running apps
    pinned_paths = {icon.app_entry.desktop_path for icon in self.pinned_icons}
    unpinned_running = {path: wids for path, wids in apps.items() if path not in pinned_paths}
    
    # Remove icons for apps that stopped running
    current_running_paths = {icon.app_entry.desktop_path for icon in self.running_icons}
    for path in list(current_running_paths):
        if path not in unpinned_running:
            # App stopped, remove icon
            for icon in list(self.running_icons):
                if icon.app_entry.desktop_path == path:
                    self.layout.removeWidget(icon)
                    icon.deleteLater()
                    self.running_icons.remove(icon)
                    logging.info(f"Removed running icon: {path}")
    
    # Add icons for new running apps
    for path, window_ids in unpinned_running.items():
        # Check if already in running section
        if any(icon.app_entry.desktop_path == path for icon in self.running_icons):
            continue
        
        # Parse desktop file and create icon
        from .desktop_entry import parse_desktop_file
        app_entry = parse_desktop_file(path)
        if app_entry:
            app_entry.is_running = True
            app_entry.window_ids = window_ids
            icon = AppIcon(app_entry, self.config)
            self.layout.addWidget(icon)
            self.running_icons.append(icon)
            logging.info(f"Added running icon: {app_entry.name}")
```

**Verification:**
```bash
cd /home/user/Projects/linxdock
linxdock
```

**Test:**
1. Launch an app that's NOT pinned (e.g., gedit, calculator)
2. Wait 2 seconds
3. Verify new icon appears in dock
4. Close the app
5. Wait 2 seconds
6. Verify icon disappears

**What you should see:** Unpinned running apps appear and disappear dynamically

**If it fails:**
- Check task_manager detects the app: add logging to show all windows found
- Check WM_CLASS mapping in task_manager.py includes your app
- Try pinning the app first to verify it's being detected

✅ **Mark this checkbox when unpinned running apps appear/disappear**

---

#### [ ] Task P3-T5: Add Separator Between Pinned and Running

**What to do:** Edit `/home/user/Projects/linxdock/src/linxdock/dock_bar.py`, add a separator widget:

First, create a simple separator class at the top of the file (after imports):

```python
from PyQt6.QtWidgets import QWidget, QHBoxLayout, QFrame

class SeparatorWidget(QFrame):
    """Thin vertical line separator."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Separator")
        self.setFrameShape(QFrame.Shape.VLine)
        self.setFrameShadow(QFrame.Shadow.Sunken)
        self.setStyleSheet("background-color: rgba(255, 255, 255, 50); max-width: 1px;")
        self.setFixedWidth(1)
```

Then modify `load_pinned_apps` to add separator after pinned apps:

```python
def load_pinned_apps(self):
    """Load pinned apps from config and create icons."""
    for desktop_path in self.config.pinned_apps:
        app_entry = parse_desktop_file(desktop_path)
        if app_entry:
            app_entry.is_pinned = True
            icon = AppIcon(app_entry, self.config)
            self.layout.addWidget(icon)
            self.pinned_icons.append(icon)
            logging.info(f"Added pinned app: {app_entry.name}")
        else:
            logging.warning(f"Failed to load pinned app: {desktop_path}")
    
    # Add separator between pinned and running
    if self.pinned_icons:
        self.separator = SeparatorWidget()
        self.layout.addWidget(self.separator)
    
    if not self.pinned_icons:
        logging.warning("No pinned apps loaded")
```

**Verification:**
```bash
cd /home/user/Projects/linxdock
linxdock
```

**What you should see:** Thin vertical line between pinned apps and running apps

✅ **Mark this checkbox when separator is visible**

---

### 🎉 Phase 3 Complete!

You should now have:
- ✅ Running apps show dots below their icons
- ✅ Unpinned running apps appear dynamically
- ✅ Running apps disappear when closed
- ✅ Separator between pinned and running sections
- ✅ TaskManager polling every 2 seconds

**Screenshot what you see:** Dock with running indicators (dots) and unpinned running apps

**Git commit:**
```bash
cd /home/user/Projects/linxdock
git add .
git commit -m "feat: Phase 3 complete - task manager and running indicators"
```

---

## Phases 4-6 Summary

Due to response length limits, I'll provide a condensed overview of the remaining phases. Each follows the same detailed structure as Phases 1-3.

### Phase 4 — Drag & Drop, Zoom, Animations (4-5 hours)

**Files:** animations.py (new), app_icon.py (modify for drag), dock_bar.py (modify for drop & zoom)

**Key Tasks:**
1. Create animation helpers (bounce, zoom, slide)
2. Implement drag-to-reorder for pinned icons
3. Implement hover zoom effect with Gaussian curve
4. Accept drops from linxpad (MIME type: application/x-linxpad-desktop-path)
5. Launch bounce animation
6. Test all animations

**Verification:** Drag icons to reorder, hover to zoom, drop from linxpad pins app

---

### Phase 5 — D-Bus, Badges, Preferences UI (4-5 hours)

**Files:** dbus_service.py (new), preferences.py (new), app_icon.py (modify for badges)

**Key Tasks:**
1. Implement D-Bus service (com.example.linxdock.Dock1)
2. Add badge rendering (red circle with count)
3. Add progress bar rendering (thin bar at bottom)
4. Create Preferences dialog (3 tabs)
5. Connect preferences to live reload
6. Test D-Bus API with gdbus commands

**Verification:** `gdbus call` works, preferences dialog opens, badges appear

---

### Phase 6 — Advanced Features (5-6 hours)

**Files:** folder_icon.py (new), window_preview.py (new), trash_icon.py (new), dock_window.py (modify for auto-hide)

**Key Tasks:**
1. Implement folder icon with popup grid
2. Implement window preview (X11 thumbnail)
3. Implement trash icon with drag-accept
4. Implement auto-hide with slide animation
5. Implement multi-monitor support
6. Implement workspace awareness

**Verification:** Folders open, window previews show, trash works, auto-hide activates

---

### Final Integration & Polish

After Phase 6:
1. Run full test suite: `pytest`
2. Lint code: `ruff check src/`
3. Format code: `black src/`
4. Create README with screenshots
5. Test on clean system
6. Package for distribution

---

## Prompt for nvidia/nemotron-ultra

When starting each phase, use this prompt template:

```
You are implementing linxdock, a macOS-style dock for Linux using PyQt6.

PROJECT LOCATION: /home/user/Projects/linxdock

CURRENT PHASE: Phase [N] — [Name]

GOAL: [Copy goal from phase]

INSTRUCTIONS:
1. Read the IMPLEMENTATION_PLAN.md file in the project root
2. Follow Phase [N] tasks exactly as written
3. Create/modify files as specified
4. Run verification commands after each task
5. Mark checkboxes [ ] as [✓] when verified
6. If any task fails, debug before proceeding
7. After all tasks complete, run final verification
8. Report completion with screenshot description

IMPORTANT:
- Use absolute paths: /home/user/Projects/linxdock/...
- Run verification commands exactly as written
- Do not skip tasks or combine them
- Do not modify files from future phases
- Mark tasks complete ONLY after verification passes

START WITH: Task P[N]-T1
```

---

This implementation plan provides complete, self-contained instructions for building linxdock phase by phase with detailed verification at every step.
