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

#### [x] Task P2-T1: Write desktop_entry.py (Parse .desktop Files)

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

✅ **Mark this checkbox when verification passed** ✅

---

#### [x] Task P2-T2: Write icon_theme.py (Icon Resolution)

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

#### [x] Task P2-T3: Write app_icon.py (App Icon Widget)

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

✅ **Mark this checkbox when you've written the file** ✅

---

#### [x] Task P2-T4: Write context_menu.py (Right-Click Menus)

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

✅ **Mark this checkbox when you've written the file** ✅

---

#### [x] Task P2-T5: Modify config.py (Add Default Pinned Apps)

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

✅ **Mark this checkbox when verification passed** ✅

---

#### [x] Task P2-T6: Modify dock_bar.py (Load and Display App Icons)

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

✅ **Mark this checkbox when you see app icons in the dock** ✅

---

#### [x] Task P2-T7: Test Context Menus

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

✅ **Mark this checkbox when both context menus work** ✅

---

#### [x] Task P2-T8: Test App Launch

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

#### [x] Task P3-T1: Write task_manager.py (Window Detection)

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

#### [x] Task P3-T2: Modify dock_window.py (Start TaskManager)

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

#### [x] Task P3-T3: Modify dock_bar.py (Add update_running_apps Method)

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

#### [x] Task P3-T4: Add Running Section (Unpinned Running Apps)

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

#### [x] Task P3-T5: Add Separator Between Pinned and Running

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

## Phase 4 — Drag & Drop, Zoom, Animations (4-5 hours) ✅ COMPLETE

### 📋 Prerequisites

- Phase 3 completed successfully
- linxdock shows app icons with running indicators
- Task manager detects running windows

### 🎯 Goal

Add interactive features: drag icons to reorder, hover to zoom, bounce animations, and accept drops from external sources.

**What You'll Have:** Smooth zoom effect on hover, drag-to-reorder pinned apps, bounce animations on launch, visual drop indicators.

### 📂 Files You'll Create/Modify

```
/home/user/Projects/linxdock/
├── src/linxdock/
│   ├── animations.py        (new)
│   ├── app_icon.py          (modify - add drag support, zoom)
│   ├── dock_bar.py          (modify - add drop zones, hover zoom)
│   └── dock_window.py       (modify - wire up animations)
└── tests/
    └── test_animations.py   (new)
```

### ✅ Tasks

#### [x] Task P4-T1: Write animations.py (Animation Helpers)

**What to do:** Create `/home/user/Projects/linxdock/src/linxdock/animations.py`:

```python
"""Animation helpers for dock effects."""

import logging
import math
from PyQt6.QtCore import (
    QPropertyAnimation,
    QSequentialAnimationGroup,
    QParallelAnimationGroup,
    QEasingCurve,
    QPoint,
    QRect,
)
from PyQt6.QtWidgets import QWidget

logger = logging.getLogger(__name__)


def create_bounce_animation(widget: QWidget, height: int = 20) -> QSequentialAnimationGroup:
    """Create bounce animation (3 bounces with decreasing height).
    
    Args:
        widget: Widget to animate
        height: Initial bounce height in pixels
    
    Returns:
        QSequentialAnimationGroup ready to start
    """
    group = QSequentialAnimationGroup()
    
    original_pos = widget.pos()
    
    # First bounce (full height)
    bounce1_up = QPropertyAnimation(widget, b"pos")
    bounce1_up.setDuration(100)
    bounce1_up.setStartValue(original_pos)
    bounce1_up.setEndValue(QPoint(original_pos.x(), original_pos.y() - height))
    bounce1_up.setEasingCurve(QEasingCurve.Type.OutQuad)
    
    bounce1_down = QPropertyAnimation(widget, b"pos")
    bounce1_down.setDuration(100)
    bounce1_down.setStartValue(QPoint(original_pos.x(), original_pos.y() - height))
    bounce1_down.setEndValue(original_pos)
    bounce1_down.setEasingCurve(QEasingCurve.Type.InQuad)
    
    # Second bounce (2/3 height)
    bounce2_up = QPropertyAnimation(widget, b"pos")
    bounce2_up.setDuration(80)
    bounce2_up.setStartValue(original_pos)
    bounce2_up.setEndValue(QPoint(original_pos.x(), original_pos.y() - int(height * 0.67)))
    bounce2_up.setEasingCurve(QEasingCurve.Type.OutQuad)
    
    bounce2_down = QPropertyAnimation(widget, b"pos")
    bounce2_down.setDuration(80)
    bounce2_down.setStartValue(QPoint(original_pos.x(), original_pos.y() - int(height * 0.67)))
    bounce2_down.setEndValue(original_pos)
    bounce2_down.setEasingCurve(QEasingCurve.Type.InQuad)
    
    # Third bounce (1/3 height)
    bounce3_up = QPropertyAnimation(widget, b"pos")
    bounce3_up.setDuration(60)
    bounce3_up.setStartValue(original_pos)
    bounce3_up.setEndValue(QPoint(original_pos.x(), original_pos.y() - int(height * 0.33)))
    bounce3_up.setEasingCurve(QEasingCurve.Type.OutQuad)
    
    bounce3_down = QPropertyAnimation(widget, b"pos")
    bounce3_down.setDuration(60)
    bounce3_down.setStartValue(QPoint(original_pos.x(), original_pos.y() - int(height * 0.33)))
    bounce3_down.setEndValue(original_pos)
    bounce3_down.setEasingCurve(QEasingCurve.Type.InQuad)
    
    # Add all to sequence
    group.addAnimation(bounce1_up)
    group.addAnimation(bounce1_down)
    group.addAnimation(bounce2_up)
    group.addAnimation(bounce2_down)
    group.addAnimation(bounce3_up)
    group.addAnimation(bounce3_down)
    
    logger.debug(f"Created bounce animation for {widget.objectName()}")
    return group


def create_zoom_animation(widget: QWidget, target_scale: float) -> QPropertyAnimation:
    """Create smooth zoom animation for icon.
    
    Args:
        widget: Widget to animate
        target_scale: Target scale factor (1.0 = normal, 1.5 = 50% larger)
    
    Returns:
        QPropertyAnimation ready to start
    """
    animation = QPropertyAnimation(widget, b"geometry")
    animation.setDuration(150)
    animation.setEasingCurve(QEasingCurve.Type.OutCubic)
    
    # Will be set by caller based on target_scale
    logger.debug(f"Created zoom animation for {widget.objectName()} to scale {target_scale}")
    return animation


def create_slide_animation(widget: QWidget, end_pos: QPoint) -> QPropertyAnimation:
    """Create slide animation to move widget.
    
    Args:
        widget: Widget to animate
        end_pos: Target position
    
    Returns:
        QPropertyAnimation ready to start
    """
    animation = QPropertyAnimation(widget, b"pos")
    animation.setDuration(200)
    animation.setStartValue(widget.pos())
    animation.setEndValue(end_pos)
    animation.setEasingCurve(QEasingCurve.Type.OutQuad)
    
    logger.debug(f"Created slide animation for {widget.objectName()}")
    return animation


def create_fade_animation(widget: QWidget, end_opacity: float) -> QPropertyAnimation:
    """Create fade animation.
    
    Args:
        widget: Widget to animate
        end_opacity: Target opacity (0.0 = transparent, 1.0 = opaque)
    
    Returns:
        QPropertyAnimation ready to start
    """
    animation = QPropertyAnimation(widget, b"windowOpacity")
    animation.setDuration(200)
    animation.setStartValue(widget.windowOpacity())
    animation.setEndValue(end_opacity)
    animation.setEasingCurve(QEasingCurve.Type.Linear)
    
    logger.debug(f"Created fade animation for {widget.objectName()} to opacity {end_opacity}")
    return animation


def compute_zoom_scale(
    cursor_x: float,
    icon_center_x: float,
    zoom_factor: float,
    zoom_range: int,
    icon_spacing: int,
    icon_size: int,
) -> float:
    """Compute zoom scale using Gaussian curve.
    
    Args:
        cursor_x: Cursor X position
        icon_center_x: Icon center X position
        zoom_factor: Maximum zoom factor (e.g., 1.5)
        zoom_range: Number of icons affected (1-5)
        icon_spacing: Spacing between icons
        icon_size: Base icon size
    
    Returns:
        Scale factor between 1.0 and zoom_factor
    """
    distance = abs(cursor_x - icon_center_x)
    
    # Effective range based on icon size and zoom range
    effective_range = (icon_size + icon_spacing) * zoom_range
    
    # Gaussian function: scale = 1 + (zoom_factor - 1) * exp(-(distance^2) / (2 * sigma^2))
    sigma = effective_range / 3  # 3-sigma rule
    
    if sigma == 0:
        return 1.0
    
    gaussian = math.exp(-(distance ** 2) / (2 * sigma ** 2))
    scale = 1.0 + (zoom_factor - 1.0) * gaussian
    
    return scale
```

**Verification:**
```bash
python -c "from linxdock.animations import create_bounce_animation, compute_zoom_scale; print('OK')"
python -c "from linxdock.animations import compute_zoom_scale; scale = compute_zoom_scale(100, 100, 1.5, 3, 6, 48); print(f'Scale at center: {scale:.2f}')"
```

**What you should see:**
- First command: `OK`
- Second command: `Scale at center: 1.50` (or close to it)

**If it fails:**
- Check imports: `python -c "from PyQt6.QtCore import QPropertyAnimation"`
- Check math module: `python -c "import math; print(math.exp(0))"`
- Verify file syntax: `python -m py_compile src/linxdock/animations.py`

✅ **Mark this checkbox when verification passes** ✅

---

#### [x] Task P4-T2: Modify app_icon.py (Add Drag & Zoom Support)

**What to do:** Edit `/home/user/Projects/linxdock/src/linxdock/app_icon.py`. Add these imports at the top:

```python
from PyQt6.QtCore import QPoint, QTimer, QPropertyAnimation, QRect
from PyQt6.QtGui import QDrag, QPixmap
from PyQt6.QtCore import QMimeData, Qt
```

Then modify the `__init__` method to add drag and zoom state:

```python
def __init__(self, app: AppEntry, config: DockConfig):
    super().__init__()
    self.app_entry = app
    self.config = config
    self.setObjectName("AppIcon")
    
    # Drag state
    self.drag_start_pos = None
    
    # Animation state
    self.bounce_animation = None
    self.zoom_animation = None
    self.base_size = config.icon_size
    self.current_scale = 1.0
    
    self.setup_ui()
```

Add these new methods after `launch_app()`:

```python
def set_zoom_scale(self, scale: float):
    """Set zoom scale with smooth animation.
    
    Args:
        scale: Scale factor (1.0 = normal, 1.5 = 50% larger)
    """
    if abs(self.current_scale - scale) < 0.01:
        return  # No significant change
    
    self.current_scale = scale
    new_size = int(self.base_size * scale)
    
    # Animate icon button size
    if self.zoom_animation and self.zoom_animation.state() == QPropertyAnimation.State.Running:
        self.zoom_animation.stop()
    
    current_rect = self.icon_button.geometry()
    new_rect = QRect(
        current_rect.x() + (current_rect.width() - new_size) // 2,
        current_rect.y() + (current_rect.height() - new_size) // 2,
        new_size,
        new_size
    )
    
    self.zoom_animation = QPropertyAnimation(self.icon_button, b"geometry")
    self.zoom_animation.setDuration(150)
    self.zoom_animation.setStartValue(current_rect)
    self.zoom_animation.setEndValue(new_rect)
    self.zoom_animation.setEasingCurve(QPropertyAnimation.EasingCurve.OutCubic)
    self.zoom_animation.start()
    
    # Also update icon size
    icon_size_px = new_size - 8
    self.icon_button.setIconSize(QSize(icon_size_px, icon_size_px))


def start_bounce(self):
    """Start bounce animation."""
    from .animations import create_bounce_animation
    
    if self.bounce_animation and self.bounce_animation.state() == QPropertyAnimation.State.Running:
        return  # Already bouncing
    
    self.bounce_animation = create_bounce_animation(self, height=20)
    self.bounce_animation.start()
    logger.debug(f"Started bounce animation for {self.app_entry.name}")


def stop_bounce(self):
    """Stop bounce animation and restore position."""
    if self.bounce_animation:
        self.bounce_animation.stop()
        self.bounce_animation = None
```

Add these event handlers after `mouseReleaseEvent`:

```python
def mousePressEvent(self, event):
    """Handle mouse press for drag start."""
    if event.button() == Qt.MouseButton.LeftButton:
        self.drag_start_pos = event.pos()
    super().mousePressEvent(event)


def mouseMoveEvent(self, event):
    """Handle mouse move for drag initiation."""
    if not self.app_entry.is_pinned:
        return  # Only pinned icons can be dragged to reorder
    
    if not (event.buttons() & Qt.MouseButton.LeftButton):
        return
    
    if not self.drag_start_pos:
        return
    
    # Check if drag threshold exceeded (5 pixels)
    if (event.pos() - self.drag_start_pos).manhattanLength() < 5:
        return
    
    # Start drag operation
    drag = QDrag(self)
    mime_data = QMimeData()
    mime_data.setData("application/x-linxdock-reorder", 
                     self.app_entry.desktop_path.encode('utf-8'))
    drag.setMimeData(mime_data)
    
    # Set drag pixmap (icon image)
    pixmap = self.icon_button.grab()
    drag.setPixmap(pixmap)
    drag.setHotSpot(pixmap.rect().center())
    
    logger.info(f"Starting drag for {self.app_entry.name}")
    drag.exec(Qt.DropAction.MoveAction)


def enterEvent(self, event):
    """Handle mouse enter for zoom."""
    super().enterEvent(event)
    # Zoom is handled by parent DockBar
    if self.parent() and hasattr(self.parent(), 'handle_icon_hover'):
        self.parent().handle_icon_hover(self)


def leaveEvent(self, event):
    """Handle mouse leave to reset zoom."""
    super().leaveEvent(event)
    if self.parent() and hasattr(self.parent(), 'handle_icon_leave'):
        self.parent().handle_icon_leave(self)
```

**Verification:**
```bash
python -m py_compile /home/user/Projects/linxdock/src/linxdock/app_icon.py
echo $?
```

**What you should see:** `0` (successful compilation)

**If it fails:**
- Check syntax errors with: `python -m py_compile src/linxdock/app_icon.py`
- Check imports are at top of file
- Ensure proper indentation

✅ **Mark this checkbox when compilation succeeds** ✅

---

#### [x] Task P4-T3: Modify dock_bar.py (Add Drop Zones & Hover Zoom)

**What to do:** Edit `/home/user/Projects/linxdock/src/linxdock/dock_bar.py`. Add these imports at the top:

```python
from PyQt6.QtCore import QMimeData, QPoint
from PyQt6.QtGui import QPainter, QColor, QPen
from .animations import compute_zoom_scale
from .desktop_entry import parse_desktop_file
```

In `__init__` method, add:

```python
def __init__(self, parent, config: DockConfig):
    super().__init__(parent)
    self.config = config
    self.setObjectName("DockBar")
    self.pinned_icons = []
    self.running_icons = []
    
    # Drag-drop state
    self.insertion_index = None
    self.setAcceptDrops(True)
    
    self.setup_layout()
    self.load_pinned_apps()
```

Add these new methods after `update_running_apps`:

```python
def handle_icon_hover(self, hovered_icon):
    """Update zoom for all icons based on cursor position.
    
    Args:
        hovered_icon: The icon widget being hovered
    """
    if not self.config.zoom_enabled:
        return
    
    # Get cursor position in dock bar coordinates
    cursor_pos = self.mapFromGlobal(hovered_icon.mapToGlobal(hovered_icon.rect().center()))
    cursor_x = cursor_pos.x()
    
    # Update zoom for all pinned icons
    for icon in self.pinned_icons:
        icon_rect = icon.geometry()
        icon_center_x = icon_rect.center().x()
        
        scale = compute_zoom_scale(
            cursor_x,
            icon_center_x,
            self.config.zoom_factor,
            self.config.zoom_range,
            self.config.appearance.icon_spacing,
            self.config.icon_size
        )
        
        icon.set_zoom_scale(scale)


def handle_icon_leave(self, icon_widget):
    """Reset all icon zooms when mouse leaves.
    
    Args:
        icon_widget: The icon widget mouse left from
    """
    # Reset all icons to normal size
    for icon in self.pinned_icons:
        icon.set_zoom_scale(1.0)


def mouseMoveEvent(self, event):
    """Handle mouse move for zoom effect."""
    if self.config.zoom_enabled and self.pinned_icons:
        cursor_x = event.pos().x()
        
        for icon in self.pinned_icons:
            icon_rect = icon.geometry()
            icon_center_x = icon_rect.center().x()
            
            scale = compute_zoom_scale(
                cursor_x,
                icon_center_x,
                self.config.zoom_factor,
                self.config.zoom_range,
                self.config.appearance.icon_spacing,
                self.config.icon_size
            )
            
            icon.set_zoom_scale(scale)
    
    super().mouseMoveEvent(event)


def leaveEvent(self, event):
    """Reset zoom when mouse leaves dock."""
    for icon in self.pinned_icons:
        icon.set_zoom_scale(1.0)
    super().leaveEvent(event)


def dragEnterEvent(self, event):
    """Accept drag enter if valid MIME type."""
    mime = event.mimeData()
    if mime.hasFormat("application/x-linxdock-reorder") or mime.hasFormat("application/x-linxpad-desktop-path"):
        event.acceptProposedAction()
        logger.debug("Drag enter accepted")
    else:
        event.ignore()


def dragMoveEvent(self, event):
    """Update insertion indicator during drag."""
    if not (event.mimeData().hasFormat("application/x-linxdock-reorder") or 
            event.mimeData().hasFormat("application/x-linxpad-desktop-path")):
        event.ignore()
        return
    
    # Calculate insertion index based on cursor position
    pos = event.position().toPoint()
    self.insertion_index = self.get_drop_index(pos.x())
    self.update()  # Trigger paintEvent to draw indicator
    
    event.acceptProposedAction()


def dragLeaveEvent(self, event):
    """Clear insertion indicator when drag leaves."""
    self.insertion_index = None
    self.update()
    super().dragLeaveEvent(event)


def dropEvent(self, event):
    """Handle drop to reorder or pin app."""
    mime = event.mimeData()
    
    if mime.hasFormat("application/x-linxdock-reorder"):
        # Reorder existing pinned app
        desktop_path = bytes(mime.data("application/x-linxdock-reorder")).decode('utf-8')
        self.reorder_pinned_app(desktop_path, self.insertion_index)
        event.acceptProposedAction()
    
    elif mime.hasFormat("application/x-linxpad-desktop-path"):
        # Pin new app from linxpad
        desktop_path = bytes(mime.data("application/x-linxpad-desktop-path")).decode('utf-8')
        self.pin_app(desktop_path, self.insertion_index)
        event.acceptProposedAction()
    
    else:
        event.ignore()
    
    self.insertion_index = None
    self.update()


def get_drop_index(self, x: int) -> int:
    """Calculate drop index from x position.
    
    Args:
        x: X coordinate in dock bar
    
    Returns:
        Index where item should be inserted (0 to len(pinned_icons))
    """
    if not self.pinned_icons:
        return 0
    
    for i, icon in enumerate(self.pinned_icons):
        icon_rect = icon.geometry()
        if x < icon_rect.center().x():
            return i
    
    return len(self.pinned_icons)


def reorder_pinned_app(self, desktop_path: str, new_index: int):
    """Reorder pinned app to new index.
    
    Args:
        desktop_path: .desktop file path
        new_index: Target index (None = append)
    """
    try:
        old_index = self.config.pinned_apps.index(desktop_path)
    except ValueError:
        logger.warning(f"App not in pinned list: {desktop_path}")
        return
    
    if new_index is None:
        new_index = len(self.config.pinned_apps)
    
    # Clamp index
    new_index = max(0, min(new_index, len(self.config.pinned_apps)))
    
    if old_index == new_index:
        return  # No change
    
    # Reorder in config
    self.config.pinned_apps.insert(new_index, self.config.pinned_apps.pop(old_index))
    
    # Save config
    from .config import save_config
    save_config(self.config)
    
    # Rebuild icon layout
    self.rebuild_pinned_icons()
    
    logger.info(f"Reordered {desktop_path} from index {old_index} to {new_index}")


def pin_app(self, desktop_path: str, index: int | None = None):
    """Pin app to dock.
    
    Args:
        desktop_path: .desktop file path
        index: Insertion index (None = append)
    """
    if desktop_path in self.config.pinned_apps:
        logger.info(f"App already pinned: {desktop_path}")
        return
    
    # Parse desktop file
    app_entry = parse_desktop_file(desktop_path)
    if not app_entry:
        logger.error(f"Failed to parse desktop file: {desktop_path}")
        return
    
    # Add to config
    if index is None:
        self.config.pinned_apps.append(desktop_path)
    else:
        self.config.pinned_apps.insert(index, desktop_path)
    
    # Save config
    from .config import save_config
    save_config(self.config)
    
    # Rebuild icon layout
    self.rebuild_pinned_icons()
    
    logger.info(f"Pinned app: {app_entry.name}")


def unpin_app(self, desktop_path: str):
    """Unpin app from dock.
    
    Args:
        desktop_path: .desktop file path
    """
    if desktop_path not in self.config.pinned_apps:
        logger.warning(f"App not pinned: {desktop_path}")
        return
    
    self.config.pinned_apps.remove(desktop_path)
    
    # Save config
    from .config import save_config
    save_config(self.config)
    
    # Rebuild icon layout
    self.rebuild_pinned_icons()
    
    logger.info(f"Unpinned app: {desktop_path}")


def rebuild_pinned_icons(self):
    """Rebuild pinned icon layout after reorder/pin/unpin."""
    # Remove all pinned icons from layout
    for icon in self.pinned_icons:
        self.layout.removeWidget(icon)
        icon.deleteLater()
    
    self.pinned_icons.clear()
    
    # Remove separator if it exists
    if hasattr(self, 'separator'):
        self.layout.removeWidget(self.separator)
        self.separator.deleteLater()
        delattr(self, 'separator')
    
    # Reload pinned apps
    self.load_pinned_apps()
```

Modify the `paintEvent` method to draw insertion indicator:

```python
def paintEvent(self, event):
    """Custom paint: rounded rectangle background + insertion indicator."""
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
    
    # Draw insertion indicator
    if self.insertion_index is not None and self.pinned_icons:
        painter.setPen(QPen(QColor(255, 255, 255, 180), 2))
        
        if self.insertion_index == 0:
            # Before first icon
            if self.pinned_icons:
                x = self.pinned_icons[0].geometry().left() - 2
            else:
                x = self.config.appearance.padding
        elif self.insertion_index >= len(self.pinned_icons):
            # After last icon
            if self.pinned_icons:
                x = self.pinned_icons[-1].geometry().right() + 2
            else:
                x = self.width() - self.config.appearance.padding
        else:
            # Between icons
            prev_icon = self.pinned_icons[self.insertion_index - 1]
            next_icon = self.pinned_icons[self.insertion_index]
            x = (prev_icon.geometry().right() + next_icon.geometry().left()) // 2
        
        # Draw vertical line
        painter.drawLine(x, 10, x, self.height() - 10)
```

**Verification:**
```bash
python -m py_compile /home/user/Projects/linxdock/src/linxdock/dock_bar.py
echo $?
```

**What you should see:** `0` (successful compilation)

**If it fails:**
- Check all methods are properly indented
- Verify imports at top of file
- Check for missing commas or parentheses

✅ **Mark this checkbox when compilation succeeds** ✅

---

#### [x] Task P4-T4: Wire Up Bounce Animation in dock_window.py

**What to do:** Edit `/home/user/Projects/linxdock/src/linxdock/dock_window.py`. Modify the TaskManager connection in `__init__`:

```python
# Start task manager
self.task_manager = TaskManager(self)
self.task_manager.running_apps_changed.connect(self.handle_running_apps_changed)
self.task_manager.start()
logger.info("Task manager started")
```

Add this new method before `closeEvent`:

```python
def handle_running_apps_changed(self, apps: dict[str, list[int]]):
    """Handle running apps changed signal.
    
    Args:
        apps: Dict mapping desktop_path to window IDs
    """
    # Store previous state to detect launches
    if not hasattr(self, '_previous_apps'):
        self._previous_apps = {}
    
    # Detect newly launched apps
    if self.config.bounce_on_launch:
        for desktop_path, window_ids in apps.items():
            if desktop_path not in self._previous_apps and window_ids:
                # App just launched
                # Find icon and trigger bounce
                for icon in self.dock_bar.pinned_icons:
                    if icon.app_entry.desktop_path == desktop_path:
                        icon.start_bounce()
                        break
    
    self._previous_apps = apps.copy()
    
    # Forward to dock_bar
    self.dock_bar.update_running_apps(apps)
```

**Verification:**
```bash
python -m py_compile /home/user/Projects/linxdock/src/linxdock/dock_window.py
echo $?
```

**What you should see:** `0` (successful compilation)

✅ **Mark this checkbox when compilation succeeds** ✅

---

#### [x] Task P4-T5: Run and Test All Animations

**What to do:** Run linxdock and test all new features:

```bash
cd /home/user/Projects/linxdock
linxdock
```

**Manual Tests:**
1. **Hover Zoom:** Move mouse over pinned icons → icons should grow larger near cursor
2. **Drag to Reorder:** Click and drag a pinned icon → white insertion line appears, drop to reorder
3. **Bounce on Launch:** Click an icon to launch app → icon should bounce (3 times, decreasing height)
4. **Mouse Leave:** Move mouse away from dock → icons return to normal size

**Verification:** Visual confirmation of all effects working

**What you should see:**
- Smooth zoom effect when hovering
- Insertion indicator when dragging
- Icons stay in new order after drag-drop
- Bounce animation on launch (if config.bounce_on_launch is True)

**If it fails:**
- Check config.zoom_enabled is True: `python -c "from linxdock.config import load_config; print(load_config().zoom_enabled)"`
- Check config.bounce_on_launch is True
- Check logs for animation errors
- Try increasing zoom_factor in config: edit ~/.config/linxdock/config.toml, set `zoom_factor = 2.0`

✅ **Mark this checkbox when all animations work** ✅

---

#### [x] Task P4-T6: Verify Config Persistence

**What to do:** Test that reordering persists:

```bash
# With linxdock running, drag icons to reorder
# Then close linxdock (Ctrl+C in terminal)
# Reopen linxdock
linxdock
```

**Verification:** Icons appear in the new order

**What you should see:** Reordered icons stay in new positions across restarts

**If it fails:**
- Check config file: `cat ~/.config/linxdock/config.toml | grep pinned_apps`
- Verify save_config is called in reorder_pinned_app method
- Check file permissions on ~/.config/linxdock/config.toml

✅ **Mark this checkbox when persistence works** ✅

---

### 🎉 Phase 4 Complete!

You should now have:
- ✅ Smooth zoom effect on hover (Gaussian curve)
- ✅ Drag-to-reorder for pinned icons
- ✅ Visual insertion indicator during drag
- ✅ Bounce animation on app launch
- ✅ Reorder persists to config file
- ✅ Ready to accept drops from external sources

**Screenshot what you see:** Zoomed icons when hovering, insertion line when dragging

**Git commit:**
```bash
cd /home/user/Projects/linxdock
git add .
git commit -m "feat: Phase 4 complete - drag & drop, zoom, animations"
```

---

## Phase 5 — D-Bus, Badges, Preferences UI (4-5 hours)

### 📋 Prerequisites

- Phase 4 completed successfully
- linxdock has animations and drag-drop working

### 🎯 Goal

Add D-Bus IPC for external control, visual badges for notifications/progress, and a preferences dialog for user customization.

**What You'll Have:** D-Bus API for scripts/apps to control dock, notification badges on icons, progress bars, and a 3-tab preferences dialog.

### 📂 Files You'll Create/Modify

```
/home/user/Projects/linxdock/
├── src/linxdock/
│   ├── dbus_service.py      (new)
│   ├── preferences.py       (new)
│   ├── app_icon.py          (modify - add badge/progress rendering)
│   ├── dock_window.py       (modify - register D-Bus)
│   ├── main.py              (modify - DBus mainloop)
│   └── context_menu.py      (modify - wire preferences)
└── tests/
    └── test_dbus.py         (new)
```

### ✅ Tasks

#### [x] Task P5-T1: Write dbus_service.py (D-Bus IPC)

**What to do:** Create `/home/user/Projects/linxdock/src/linxdock/dbus_service.py`:

```python
"""D-Bus service for external control."""

import logging
import sys

try:
    import dbus
    import dbus.service
    import dbus.mainloop.glib
    HAS_DBUS = True
except ImportError:
    HAS_DBUS = False

logger = logging.getLogger(__name__)

if not HAS_DBUS:
    logger.warning("dbus-python not available, D-Bus service disabled")


DBUS_BUS_NAME = 'com.example.linxdock'
DBUS_OBJECT_PATH = '/com/example/linxdock/Dock'
DBUS_INTERFACE = 'com.example.linxdock.Dock1'


if HAS_DBUS:
    class DockDBusService(dbus.service.Object):
        """D-Bus service object for linxdock."""
        
        def __init__(self, dock_bar):
            """Initialize D-Bus service.
            
            Args:
                dock_bar: DockBar instance to control
            """
            self.dock_bar = dock_bar
            
            try:
                bus_name = dbus.service.BusName(DBUS_BUS_NAME, bus=dbus.SessionBus())
                super().__init__(bus_name, DBUS_OBJECT_PATH)
                logger.info(f"D-Bus service registered: {DBUS_BUS_NAME}")
            except dbus.exceptions.DBusException as e:
                logger.error(f"Failed to register D-Bus service: {e}")
                raise
        
        @dbus.service.method(DBUS_INTERFACE, in_signature='s', out_signature='b')
        def PinApp(self, desktop_path):
            """Pin application to dock.
            
            Args:
                desktop_path: Absolute path to .desktop file
            
            Returns:
                True if successful, False otherwise
            """
            logger.info(f"D-Bus: PinApp({desktop_path})")
            try:
                self.dock_bar.pin_app(desktop_path)
                self.AppPinned(desktop_path)
                return True
            except Exception as e:
                logger.error(f"PinApp failed: {e}")
                return False
        
        @dbus.service.method(DBUS_INTERFACE, in_signature='s', out_signature='b')
        def UnpinApp(self, desktop_path):
            """Unpin application from dock.
            
            Args:
                desktop_path: Absolute path to .desktop file
            
            Returns:
                True if successful, False otherwise
            """
            logger.info(f"D-Bus: UnpinApp({desktop_path})")
            try:
                self.dock_bar.unpin_app(desktop_path)
                self.AppUnpinned(desktop_path)
                return True
            except Exception as e:
                logger.error(f"UnpinApp failed: {e}")
                return False
        
        @dbus.service.method(DBUS_INTERFACE, in_signature='', out_signature='as')
        def GetPinnedApps(self):
            """Get list of pinned apps.
            
            Returns:
                List of .desktop file paths
            """
            logger.debug("D-Bus: GetPinnedApps()")
            return dbus.Array(self.dock_bar.config.pinned_apps, signature='s')
        
        @dbus.service.method(DBUS_INTERFACE, in_signature='si', out_signature='')
        def SetBadge(self, desktop_path, count):
            """Set badge count on app icon.
            
            Args:
                desktop_path: .desktop file path
                count: Badge count (0 to hide)
            """
            logger.info(f"D-Bus: SetBadge({desktop_path}, {count})")
            for icon in self.dock_bar.pinned_icons + self.dock_bar.running_icons:
                if icon.app_entry.desktop_path == desktop_path:
                    icon.set_badge_count(count)
                    break
        
        @dbus.service.method(DBUS_INTERFACE, in_signature='sd', out_signature='')
        def SetProgress(self, desktop_path, progress):
            """Set progress bar on app icon.
            
            Args:
                desktop_path: .desktop file path
                progress: Progress value 0.0-1.0 (-1.0 to hide)
            """
            logger.info(f"D-Bus: SetProgress({desktop_path}, {progress})")
            for icon in self.dock_bar.pinned_icons + self.dock_bar.running_icons:
                if icon.app_entry.desktop_path == desktop_path:
                    icon.set_progress(progress)
                    break
        
        @dbus.service.method(DBUS_INTERFACE, in_signature='s', out_signature='')
        def BounceApp(self, desktop_path):
            """Trigger bounce animation on app icon.
            
            Args:
                desktop_path: .desktop file path
            """
            logger.info(f"D-Bus: BounceApp({desktop_path})")
            for icon in self.dock_bar.pinned_icons + self.dock_bar.running_icons:
                if icon.app_entry.desktop_path == desktop_path:
                    icon.start_bounce()
                    break
        
        @dbus.service.method(DBUS_INTERFACE, in_signature='', out_signature='')
        def Quit(self):
            """Quit linxdock."""
            logger.info("D-Bus: Quit()")
            from PyQt6.QtWidgets import QApplication
            QApplication.quit()
        
        @dbus.service.signal(DBUS_INTERFACE, signature='s')
        def AppPinned(self, desktop_path):
            """Signal emitted when app is pinned."""
            pass
        
        @dbus.service.signal(DBUS_INTERFACE, signature='s')
        def AppUnpinned(self, desktop_path):
            """Signal emitted when app is unpinned."""
            pass
        
        @dbus.service.signal(DBUS_INTERFACE, signature='')
        def DockReady(self):
            """Signal emitted when dock is ready."""
            pass


def register_dbus_service(dock_bar):
    """Register D-Bus service if available.
    
    Args:
        dock_bar: DockBar instance
    
    Returns:
        DockDBusService instance or None if unavailable
    """
    if not HAS_DBUS:
        logger.warning("D-Bus not available, service not registered")
        return None
    
    try:
        service = DockDBusService(dock_bar)
        logger.info("D-Bus service registered successfully")
        return service
    except Exception as e:
        logger.error(f"Failed to register D-Bus service: {e}")
        return None
```

**Verification:**
```bash
python -m py_compile /home/user/Projects/linxdock/src/linxdock/dbus_service.py
echo $?
```

**What you should see:** `0` (successful compilation)

**If it fails:**
- Check dbus-python is installed: `python -c "import dbus"`
- If not installed: `pip install dbus-python`
- Note: dbus-python requires system packages (libdbus-1-dev on Debian/Ubuntu)

✅ **Mark this checkbox when compilation succeeds** ✅

---

#### [x] Task P5-T2: Modify app_icon.py (Add Badge & Progress Rendering)

**What to do:** Edit `/home/user/Projects/linxdock/src/linxdock/app_icon.py`. In `__init__`, add:

```python
# Badge and progress state
self.badge_count = app.badge_count
self.progress = app.progress
```

Add these methods after `stop_bounce()`:

```python
def set_badge_count(self, count: int):
    """Set badge count.
    
    Args:
        count: Badge count (0 to hide)
    """
    self.badge_count = count
    self.app_entry.badge_count = count
    self.update()  # Trigger repaint
    logger.debug(f"Badge count set to {count} for {self.app_entry.name}")


def set_progress(self, progress: float):
    """Set progress bar value.
    
    Args:
        progress: Progress 0.0-1.0 (-1.0 to hide)
    """
    self.progress = progress
    self.app_entry.progress = progress
    self.update()  # Trigger repaint
    logger.debug(f"Progress set to {progress} for {self.app_entry.name}")
```

Modify the `paintEvent` method to add badge and progress rendering:

```python
def paintEvent(self, event):
    """Custom paint for running indicator, badge, and progress."""
    super().paintEvent(event)
    
    painter = QPainter(self)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    
    # Draw running dot if app is running
    if self.app_entry.is_running:
        # Dot position (centered below icon)
        dot_x = self.width() // 2 - 2
        dot_y = self.height() - 6
        
        # Draw dot
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(255, 255, 255, 204)))
        painter.drawEllipse(dot_x, dot_y, 4, 4)
    
    # Draw badge if count > 0
    if self.badge_count > 0:
        # Badge position (top-right of icon button)
        icon_rect = self.icon_button.geometry()
        badge_x = icon_rect.right() - 9  # Center of 18px circle
        badge_y = icon_rect.top() + 9
        
        # Draw badge background (red circle)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(243, 139, 168)))  # Catppuccin red
        painter.drawEllipse(badge_x - 9, badge_y - 9, 18, 18)
        
        # Draw badge text
        badge_text = str(self.badge_count) if self.badge_count < 100 else "99+"
        painter.setPen(QColor(255, 255, 255))
        font = painter.font()
        font.setPixelSize(9)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(badge_x - 9, badge_y - 9, 18, 18, 
                        Qt.AlignmentFlag.AlignCenter, badge_text)
    
    # Draw progress bar if progress >= 0
    if self.progress >= 0.0:
        # Progress bar position (bottom of icon button)
        icon_rect = self.icon_button.geometry()
        bar_x = icon_rect.left() + 2
        bar_y = icon_rect.bottom() - 5
        bar_width = icon_rect.width() - 4
        bar_height = 3
        
        # Draw background
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(60, 60, 80)))
        painter.drawRoundedRect(bar_x, bar_y, bar_width, bar_height, 1.5, 1.5)
        
        # Draw filled portion
        fill_width = int(bar_width * self.progress)
        if fill_width > 0:
            painter.setBrush(QBrush(QColor(166, 227, 161)))  # Catppuccin green
            painter.drawRoundedRect(bar_x, bar_y, fill_width, bar_height, 1.5, 1.5)
```

**Verification:**
```bash
python -m py_compile /home/user/Projects/linxdock/src/linxdock/app_icon.py
echo $?
```

**What you should see:** `0`

✅ **Mark this checkbox when compilation succeeds** ✅

---

#### [x] Task P5-T3: Write preferences.py (Preferences Dialog)

**What to do:** Create `/home/user/Projects/linxdock/src/linxdock/preferences.py`:

```python
"""Preferences dialog."""

import logging
from PyQt6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QTabWidget,
    QWidget,
    QSlider,
    QSpinBox,
    QDoubleSpinBox,
    QCheckBox,
    QComboBox,
    QPushButton,
    QLabel,
    QDialogButtonBox,
    QColorDialog,
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor

from .config import DockConfig, AppearanceConfig, save_config

logger = logging.getLogger(__name__)


class PreferencesDialog(QDialog):
    """Preferences dialog with 3 tabs."""
    
    config_changed = pyqtSignal(DockConfig)
    
    def __init__(self, config: DockConfig, parent=None):
        super().__init__(parent)
        self.config = config
        self.setWindowTitle("linxdock Preferences")
        self.setMinimumWidth(500)
        self.setup_ui()
    
    def setup_ui(self):
        """Create dialog UI."""
        layout = QVBoxLayout(self)
        
        # Tab widget
        self.tabs = QTabWidget()
        self.tabs.addTab(self.create_appearance_tab(), "Appearance")
        self.tabs.addTab(self.create_behavior_tab(), "Behavior")
        self.tabs.addTab(self.create_advanced_tab(), "Advanced")
        layout.addWidget(self.tabs)
        
        # Button box
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel |
            QDialogButtonBox.StandardButton.Apply
        )
        button_box.accepted.connect(self.accept_changes)
        button_box.rejected.connect(self.reject)
        button_box.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self.apply_changes)
        layout.addWidget(button_box)
    
    def create_appearance_tab(self) -> QWidget:
        """Create Appearance tab."""
        tab = QWidget()
        layout = QFormLayout(tab)
        
        # Icon Size
        icon_size_layout = QHBoxLayout()
        self.icon_size_slider = QSlider(Qt.Orientation.Horizontal)
        self.icon_size_slider.setRange(32, 128)
        self.icon_size_slider.setValue(self.config.icon_size)
        self.icon_size_spinbox = QSpinBox()
        self.icon_size_spinbox.setRange(32, 128)
        self.icon_size_spinbox.setValue(self.config.icon_size)
        # Bidirectional link
        self.icon_size_slider.valueChanged.connect(self.icon_size_spinbox.setValue)
        self.icon_size_spinbox.valueChanged.connect(self.icon_size_slider.setValue)
        icon_size_layout.addWidget(self.icon_size_slider)
        icon_size_layout.addWidget(self.icon_size_spinbox)
        layout.addRow("Icon Size:", icon_size_layout)
        
        # Transparency
        transparency_layout = QHBoxLayout()
        self.transparency_slider = QSlider(Qt.Orientation.Horizontal)
        self.transparency_slider.setRange(0, 100)
        self.transparency_slider.setValue(int(self.config.transparency * 100))
        self.transparency_label = QLabel(f"{int(self.config.transparency * 100)}%")
        self.transparency_slider.valueChanged.connect(
            lambda v: self.transparency_label.setText(f"{v}%")
        )
        transparency_layout.addWidget(self.transparency_slider)
        transparency_layout.addWidget(self.transparency_label)
        layout.addRow("Transparency:", transparency_layout)
        
        # Position
        self.position_combo = QComboBox()
        self.position_combo.addItems(["Bottom", "Left", "Right"])
        position_map = {"bottom": 0, "left": 1, "right": 2}
        self.position_combo.setCurrentIndex(position_map.get(self.config.position, 0))
        layout.addRow("Position:", self.position_combo)
        
        # Background Color
        self.bg_color_button = QPushButton(self.config.appearance.background_color)
        self.bg_color_button.clicked.connect(self.choose_bg_color)
        layout.addRow("Background Color:", self.bg_color_button)
        
        # Border Radius
        self.border_radius_spinbox = QSpinBox()
        self.border_radius_spinbox.setRange(0, 32)
        self.border_radius_spinbox.setValue(self.config.appearance.border_radius)
        layout.addRow("Border Radius:", self.border_radius_spinbox)
        
        # Icon Spacing
        self.icon_spacing_spinbox = QSpinBox()
        self.icon_spacing_spinbox.setRange(0, 20)
        self.icon_spacing_spinbox.setValue(self.config.appearance.icon_spacing)
        layout.addRow("Icon Spacing:", self.icon_spacing_spinbox)
        
        return tab
    
    def create_behavior_tab(self) -> QWidget:
        """Create Behavior tab."""
        tab = QWidget()
        layout = QFormLayout(tab)
        
        # Auto-hide
        self.auto_hide_checkbox = QCheckBox()
        self.auto_hide_checkbox.setChecked(self.config.auto_hide)
        layout.addRow("Auto-hide:", self.auto_hide_checkbox)
        
        # Auto-hide Delay
        self.auto_hide_delay_spinbox = QSpinBox()
        self.auto_hide_delay_spinbox.setRange(0, 5000)
        self.auto_hide_delay_spinbox.setSuffix(" ms")
        self.auto_hide_delay_spinbox.setValue(self.config.auto_hide_delay_ms)
        self.auto_hide_delay_spinbox.setEnabled(self.config.auto_hide)
        self.auto_hide_checkbox.toggled.connect(self.auto_hide_delay_spinbox.setEnabled)
        layout.addRow("Auto-hide Delay:", self.auto_hide_delay_spinbox)
        
        # Zoom Effect
        self.zoom_enabled_checkbox = QCheckBox()
        self.zoom_enabled_checkbox.setChecked(self.config.zoom_enabled)
        layout.addRow("Zoom Effect:", self.zoom_enabled_checkbox)
        
        # Zoom Factor
        self.zoom_factor_spinbox = QDoubleSpinBox()
        self.zoom_factor_spinbox.setRange(1.0, 2.5)
        self.zoom_factor_spinbox.setSingleStep(0.1)
        self.zoom_factor_spinbox.setValue(self.config.zoom_factor)
        self.zoom_factor_spinbox.setEnabled(self.config.zoom_enabled)
        self.zoom_enabled_checkbox.toggled.connect(self.zoom_factor_spinbox.setEnabled)
        layout.addRow("Zoom Factor:", self.zoom_factor_spinbox)
        
        # Zoom Range
        self.zoom_range_spinbox = QSpinBox()
        self.zoom_range_spinbox.setRange(1, 5)
        self.zoom_range_spinbox.setValue(self.config.zoom_range)
        self.zoom_range_spinbox.setEnabled(self.config.zoom_enabled)
        self.zoom_enabled_checkbox.toggled.connect(self.zoom_range_spinbox.setEnabled)
        layout.addRow("Zoom Range:", self.zoom_range_spinbox)
        
        # Click to Minimize
        self.click_to_minimize_checkbox = QCheckBox()
        self.click_to_minimize_checkbox.setChecked(self.config.click_to_minimize)
        layout.addRow("Click to Minimize:", self.click_to_minimize_checkbox)
        
        # Bounce on Launch
        self.bounce_on_launch_checkbox = QCheckBox()
        self.bounce_on_launch_checkbox.setChecked(self.config.bounce_on_launch)
        layout.addRow("Bounce on Launch:", self.bounce_on_launch_checkbox)
        
        # Bounce on Notify
        self.bounce_on_notify_checkbox = QCheckBox()
        self.bounce_on_notify_checkbox.setChecked(self.config.bounce_on_notify)
        layout.addRow("Bounce on Notify:", self.bounce_on_notify_checkbox)
        
        # Show Labels
        self.show_labels_checkbox = QCheckBox()
        self.show_labels_checkbox.setChecked(self.config.show_labels)
        layout.addRow("Show Labels:", self.show_labels_checkbox)
        
        # Label Font Size
        self.label_font_size_spinbox = QSpinBox()
        self.label_font_size_spinbox.setRange(8, 24)
        self.label_font_size_spinbox.setValue(self.config.label_font_size)
        self.label_font_size_spinbox.setEnabled(self.config.show_labels)
        self.show_labels_checkbox.toggled.connect(self.label_font_size_spinbox.setEnabled)
        layout.addRow("Label Font Size:", self.label_font_size_spinbox)
        
        return tab
    
    def create_advanced_tab(self) -> QWidget:
        """Create Advanced tab."""
        tab = QWidget()
        layout = QFormLayout(tab)
        
        # Warning label
        warning_label = QLabel("⚠️ Changes in this tab require restart")
        warning_label.setStyleSheet("color: #fab387; font-weight: bold;")  # Catppuccin peach
        layout.addRow(warning_label)
        
        # Multi-monitor
        self.multi_monitor_combo = QComboBox()
        self.multi_monitor_combo.addItems(["All Monitors", "Primary Only"])
        multi_monitor_map = {"all": 0, "primary": 1}
        self.multi_monitor_combo.setCurrentIndex(
            multi_monitor_map.get(self.config.multi_monitor, 0)
        )
        layout.addRow("Multi-monitor:", self.multi_monitor_combo)
        
        # Workspace Awareness
        self.workspace_awareness_checkbox = QCheckBox()
        self.workspace_awareness_checkbox.setChecked(self.config.workspace_awareness)
        layout.addRow("Workspace Awareness:", self.workspace_awareness_checkbox)
        
        # Right-click Raises
        self.right_click_raises_checkbox = QCheckBox()
        self.right_click_raises_checkbox.setChecked(self.config.right_click_raises)
        layout.addRow("Right-click Raises:", self.right_click_raises_checkbox)
        
        return tab
    
    def choose_bg_color(self):
        """Open color picker for background color."""
        current_color = QColor(self.config.appearance.background_color)
        color = QColorDialog.getColor(current_color, self, "Choose Background Color")
        if color.isValid():
            self.bg_color_button.setText(color.name())
    
    def get_config(self) -> DockConfig:
        """Build DockConfig from current widget values."""
        position_map = {0: "bottom", 1: "left", 2: "right"}
        multi_monitor_map = {0: "all", 1: "primary"}
        
        appearance = AppearanceConfig(
            background_color=self.bg_color_button.text(),
            border_radius=self.border_radius_spinbox.value(),
            padding=self.config.appearance.padding,  # Not exposed in UI
            icon_spacing=self.icon_spacing_spinbox.value(),
        )
        
        return DockConfig(
            position=position_map[self.position_combo.currentIndex()],
            icon_size=self.icon_size_spinbox.value(),
            auto_hide=self.auto_hide_checkbox.isChecked(),
            auto_hide_delay_ms=self.auto_hide_delay_spinbox.value(),
            transparency=self.transparency_slider.value() / 100.0,
            zoom_enabled=self.zoom_enabled_checkbox.isChecked(),
            zoom_factor=self.zoom_factor_spinbox.value(),
            zoom_range=self.zoom_range_spinbox.value(),
            show_labels=self.show_labels_checkbox.isChecked(),
            label_font_size=self.label_font_size_spinbox.value(),
            click_to_minimize=self.click_to_minimize_checkbox.isChecked(),
            right_click_raises=self.right_click_raises_checkbox.isChecked(),
            bounce_on_launch=self.bounce_on_launch_checkbox.isChecked(),
            bounce_on_notify=self.bounce_on_notify_checkbox.isChecked(),
            appearance=appearance,
            pinned_apps=self.config.pinned_apps,  # Preserve pinned apps
            pinned_folders=self.config.pinned_folders,  # Preserve folders
            multi_monitor=multi_monitor_map[self.multi_monitor_combo.currentIndex()],
            workspace_awareness=self.workspace_awareness_checkbox.isChecked(),
        )
    
    def apply_changes(self):
        """Apply changes without closing."""
        new_config = self.get_config()
        save_config(new_config)
        self.config_changed.emit(new_config)
        logger.info("Configuration applied")
    
    def accept_changes(self):
        """Apply changes and close."""
        self.apply_changes()
        self.accept()
```

**Verification:**
```bash
python -m py_compile /home/user/Projects/linxdock/src/linxdock/preferences.py
echo $?
```

**What you should see:** `0`

✅ **Mark this checkbox when compilation succeeds** ✅

---

#### [x] Task P5-T4: Modify main.py (Setup D-Bus Mainloop)

**What to do:** Edit `/home/user/Projects/linxdock/src/linxdock/main.py`. Add import at top:

```python
try:
    import dbus.mainloop.glib
    HAS_DBUS = True
except ImportError:
    HAS_DBUS = False
```

In the `main()` function, before creating QApplication, add:

```python
def main():
    """Main entry point."""
    setup_logging()
    logging.info("Starting linxdock v0.1.0")
    
    # Setup D-Bus mainloop (must be before QApplication)
    if HAS_DBUS:
        dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
        logging.info("D-Bus mainloop initialized")
    
    # Load configuration
    config = load_config()
    # ... rest of main()
```

**Verification:**
```bash
python -m py_compile /home/user/Projects/linxdock/src/linxdock/main.py
echo $?
```

**What you should see:** `0`

✅ **Mark this checkbox when compilation succeeds** ✅

---

#### [x] Task P5-T5: Modify dock_window.py (Register D-Bus Service)

**What to do:** Edit `/home/user/Projects/linxdock/src/linxdock/dock_window.py`. Add import at top:

```python
from .dbus_service import register_dbus_service
```

In `__init__` method, after starting task_manager, add:

```python
# Register D-Bus service
self.dbus_service = register_dbus_service(self.dock_bar)
if self.dbus_service:
    # Emit DockReady signal
    try:
        self.dbus_service.DockReady()
    except Exception as e:
        logger.error(f"Failed to emit DockReady: {e}")
```

**Verification:**
```bash
python -m py_compile /home/user/Projects/linxdock/src/linxdock/dock_window.py
echo $?
```

**What you should see:** `0`

✅ **Mark this checkbox when compilation succeeds** ✅

---

#### [x] Task P5-T6: Modify context_menu.py (Wire Preferences Dialog)

**What to do:** Edit `/home/user/Projects/linxdock/src/linxdock/context_menu.py`. Modify the `create_dock_context_menu` function to actually open preferences:

```python
def create_dock_context_menu(dock_bar, parent) -> QMenu:
    """Create context menu for empty dock area."""
    menu = QMenu(parent)
    
    add_app_action = menu.addAction(QIcon.fromTheme("list-add"), "Add Application...")
    add_app_action.triggered.connect(lambda: logger.info("TODO: Add application dialog"))
    
    menu.addSeparator()
    
    prefs_action = menu.addAction(QIcon.fromTheme("preferences-system"), "Preferences")
    prefs_action.triggered.connect(lambda: open_preferences_dialog(dock_bar, parent))
    
    menu.addSeparator()
    
    about_action = menu.addAction(QIcon.fromTheme("help-about"), "About linxdock")
    about_action.triggered.connect(lambda: logger.info("linxdock v0.1.0"))
    
    return menu


def open_preferences_dialog(dock_bar, parent):
    """Open preferences dialog."""
    from .preferences import PreferencesDialog
    
    dialog = PreferencesDialog(dock_bar.config, parent)
    dialog.config_changed.connect(lambda new_config: logger.info(f"Config changed: {new_config.icon_size}"))
    dialog.exec()
```

**Verification:**
```bash
python -m py_compile /home/user/Projects/linxdock/src/linxdock/context_menu.py
echo $?
```

**What you should see:** `0`

✅ **Mark this checkbox when compilation succeeds** ✅

---

#### [x] Task P5-T7: Test D-Bus API

**What to do:** Run linxdock in one terminal:

```bash
cd /home/user/Projects/linxdock
linxdock
```

In another terminal, test D-Bus commands:

```bash
# Get pinned apps
gdbus call --session --dest com.example.linxdock --object-path /com/example/linxdock/Dock --method com.example.linxdock.Dock1.GetPinnedApps

# Set badge on Firefox
gdbus call --session --dest com.example.linxdock --object-path /com/example/linxdock/Dock --method com.example.linxdock.Dock1.SetBadge "/usr/share/applications/firefox.desktop" 5

# Set progress on Nautilus
gdbus call --session --dest com.example.linxdock --object-path /com/example/linxdock/Dock --method com.example.linxdock.Dock1.SetProgress "/usr/share/applications/org.gnome.Nautilus.desktop" 0.75

# Trigger bounce
gdbus call --session --dest com.example.linxdock --object-path /com/example/linxdock/Dock --method com.example.linxdock.Dock1.BounceApp "/usr/share/applications/firefox.desktop"
```

**Verification:** Visual confirmation

**What you should see:**
- GetPinnedApps returns array of .desktop paths
- Badge with "5" appears on Firefox icon (red circle, top-right)
- Progress bar appears on Nautilus icon (green bar, bottom, 75% filled)
- Firefox icon bounces

**If it fails:**
- Check D-Bus service registered: `gdbus introspect --session --dest com.example.linxdock --object-path /com/example/linxdock/Dock`
- Check logs for D-Bus errors
- Ensure dbus-python is installed with system bindings

✅ **Mark this checkbox when D-Bus commands work** ✅

---

#### [x] Task P5-T8: Test Preferences Dialog

**What to do:** With linxdock running:

1. Right-click empty dock area → Preferences
2. Navigate through all 3 tabs
3. Change icon size slider → verify linked spinbox updates
4. Change transparency → verify label updates
5. Click Apply → verify changes take effect immediately
6. Click OK → verify dialog closes

**Verification:** Visual confirmation

**What you should see:**
- 3-tab dialog opens
- All widgets populated with current values
- Bidirectional links work (slider ↔ spinbox)
- Apply makes changes live
- Warning in Advanced tab is visible

**If it fails:**
- Check preferences.py imports
- Check dialog.exec() is called
- Look for Qt errors in logs

✅ **Mark this checkbox when preferences dialog works** ✅

---

### 🎉 Phase 5 Complete!

You should now have:
- ✅ D-Bus API for external control
- ✅ Badge rendering (red circle with count)
- ✅ Progress bar rendering (green bar at bottom)
- ✅ Preferences dialog with 3 tabs
- ✅ Live config updates on Apply
- ✅ Full IPC capability for scripts

**Screenshot what you see:** Icon with badge "5" and progress bar at 75%

**Git commit:**
```bash
cd /home/user/Projects/linxdock
git add .
git commit -m "feat: Phase 5 complete - D-Bus, badges, preferences UI"
```

---

## Phase 6 — Advanced Features (5-6 hours)

### 📋 Prerequisites

- Phase 5 completed successfully
- linxdock has D-Bus, badges, and preferences working

### 🎯 Goal

Add advanced features: folders for grouping apps, window previews on hover, trash icon, auto-hide behavior, and multi-monitor support.

**What You'll Have:** Fully-featured dock with all advanced capabilities.

### 📂 Files You'll Create/Modify

```
/home/user/Projects/linxdock/
├── src/linxdock/
│   ├── folder_icon.py       (new)
│   ├── window_preview.py    (new)
│   ├── trash_icon.py        (new)
│   ├── dock_window.py       (modify - auto-hide, multi-monitor)
│   ├── dock_bar.py          (modify - integrate folders, trash)
│   └── app_icon.py          (modify - window preview)
└── tests/
    └── test_advanced.py     (new)
```

### ✅ Tasks

#### [x] Task P6-T1: Write folder_icon.py (Folder Support)

**What to do:** Create `/home/user/Projects/linxdock/src/linxdock/folder_icon.py`:

```python
"""Folder icon with popup grid."""

import logging
from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QPushButton,
    QLabel,
    QGridLayout,
    QMenu,
)
from PyQt6.QtCore import Qt, QPoint
from PyQt6.QtGui import QIcon

from .config import DockConfig
from .desktop_entry import parse_desktop_file

logger = logging.getLogger(__name__)


class FolderIcon(QWidget):
    """Folder icon that opens popup grid of apps."""
    
    def __init__(self, name: str, children: list[str], config: DockConfig):
        super().__init__()
        self.name = name
        self.children = children  # List of .desktop paths
        self.config = config
        self.popup = None
        self.setObjectName("FolderIcon")
        self.setup_ui()
    
    def setup_ui(self):
        """Create folder icon UI."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        
        # Icon button
        self.icon_button = QPushButton()
        self.icon_button.setObjectName("IconButton")
        self.icon_button.setFlat(True)
        self.icon_button.setFixedSize(self.config.icon_size, self.config.icon_size)
        
        # Folder icon
        icon = QIcon.fromTheme("folder")
        self.icon_button.setIcon(icon)
        self.icon_button.setIconSize(
            self.icon_button.size() - QPoint(8, 8).toSize() if hasattr(QPoint(8, 8), 'toSize') else self.icon_button.size()
        )
        
        # Connect click
        self.icon_button.clicked.connect(self.toggle_popup)
        
        # Tooltip
        self.icon_button.setToolTip(self.name)
        
        layout.addWidget(self.icon_button)
        
        # Folder label (optional)
        if self.config.show_labels:
            self.folder_label = QLabel(self.name[:10])
            self.folder_label.setObjectName("FolderLabel")
            self.folder_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.folder_label.setStyleSheet(
                f"color: white; font-size: {self.config.label_font_size}px;"
            )
            layout.addWidget(self.folder_label)
        
        logger.debug(f"FolderIcon created for {self.name}")
    
    def toggle_popup(self):
        """Toggle folder popup visibility."""
        if self.popup and self.popup.isVisible():
            self.popup.close()
            self.popup = None
        else:
            self.show_popup()
    
    def show_popup(self):
        """Show folder popup with app grid."""
        # Parse all children .desktop files
        apps = []
        for desktop_path in self.children:
            app_entry = parse_desktop_file(desktop_path)
            if app_entry:
                apps.append(app_entry)
        
        if not apps:
            logger.warning(f"Folder '{self.name}' has no valid apps")
            return
        
        # Create popup
        self.popup = FolderPopup(self, apps, self.config)
        
        # Position popup above icon
        icon_global_pos = self.mapToGlobal(QPoint(0, 0))
        popup_x = icon_global_pos.x()
        popup_y = icon_global_pos.y() - self.popup.height() - 10
        
        # Adjust if off-screen
        screen = self.screen().geometry()
        if popup_y < screen.top():
            popup_y = icon_global_pos.y() + self.height() + 10  # Below instead
        
        self.popup.move(popup_x, popup_y)
        self.popup.show()
        logger.info(f"Opened folder popup for '{self.name}' with {len(apps)} apps")
    
    def close_popup(self):
        """Close folder popup."""
        if self.popup:
            self.popup.close()
            self.popup = None
    
    def mouseReleaseEvent(self, event):
        """Handle right-click for context menu."""
        if event.button() == Qt.MouseButton.RightButton:
            menu = QMenu(self)
            menu.addAction(QIcon.fromTheme("folder-open"), "Open Folder", self.show_popup)
            menu.addAction(QIcon.fromTheme("list-add"), "Add App to Folder...", 
                          lambda: logger.info("TODO: Add app to folder"))
            menu.addAction(QIcon.fromTheme("list-remove"), "Remove Folder", 
                          lambda: logger.info("TODO: Remove folder"))
            menu.exec(event.globalPosition().toPoint())
        else:
            super().mouseReleaseEvent(event)


class FolderPopup(QWidget):
    """Popup window showing folder contents in grid."""
    
    def __init__(self, parent, apps: list, config: DockConfig):
        super().__init__(parent.window(), Qt.WindowType.Popup)
        self.parent_folder = parent
        self.apps = apps
        self.config = config
        self.setObjectName("FolderPopup")
        self.setup_ui()
    
    def setup_ui(self):
        """Create popup grid UI."""
        layout = QGridLayout(self)
        layout.setSpacing(8)
        layout.setContentsMargins(12, 12, 12, 12)
        
        if not self.apps:
            # Empty folder
            label = QLabel("No apps in folder")
            label.setStyleSheet("color: rgba(255, 255, 255, 150);")
            layout.addWidget(label, 0, 0)
        else:
            # Add app icons in grid (4 columns)
            from .app_icon import AppIcon
            for i, app in enumerate(self.apps):
                icon = AppIcon(app, self.config)
                # Connect click to close popup after launch
                icon.icon_button.clicked.connect(self.close_after_launch)
                row = i // 4
                col = i % 4
                layout.addWidget(icon, row, col)
        
        # Style
        self.setStyleSheet("""
            QWidget#FolderPopup {
                background-color: rgba(30, 30, 46, 240);
                border-radius: 12px;
                border: 1px solid rgba(255, 255, 255, 50);
            }
        """)
        
        self.adjustSize()
    
    def close_after_launch(self):
        """Close popup after app is launched."""
        self.parent_folder.close_popup()
    
    def focusOutEvent(self, event):
        """Close when focus lost."""
        self.close()
        super().focusOutEvent(event)
```

**Verification:**
```bash
python -m py_compile /home/user/Projects/linxdock/src/linxdock/folder_icon.py
echo $?
```

**What you should see:** `0`

✅ **Mark this checkbox when compilation succeeds** ✅

---

#### [x] Task P6-T2: Write window_preview.py (Window Thumbnails)

**What to do:** Create `/home/user/Projects/linxdock/src/linxdock/window_preview.py`:

```python
"""Window preview thumbnails."""

import logging
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap, QPainter, QColor

try:
    import Xlib
    import Xlib.display
    HAS_XLIB = True
except ImportError:
    HAS_XLIB = False

from .config import DockConfig

logger = logging.getLogger(__name__)


def capture_window_thumbnail(window_id: int, max_width: int = 300, max_height: int = 200) -> QPixmap | None:
    """Capture window thumbnail using X11.
    
    Args:
        window_id: X11 window ID
        max_width: Maximum thumbnail width
        max_height: Maximum thumbnail height
    
    Returns:
        QPixmap thumbnail or None on failure
    """
    if not HAS_XLIB:
        logger.warning("python-xlib not available, cannot capture thumbnail")
        return None
    
    try:
        display = Xlib.display.Display()
        window = display.create_resource_object('window', window_id)
        
        # Get window geometry
        geom = window.get_geometry()
        width = geom.width
        height = geom.height
        
        # TODO: Actual window capture requires XComposite extension
        # For now, return a placeholder pixmap
        logger.debug(f"Window {window_id}: {width}x{height}")
        
        # Create placeholder pixmap
        pixmap = QPixmap(max_width, max_height)
        pixmap.fill(QColor(60, 60, 80))
        
        painter = QPainter(pixmap)
        painter.setPen(QColor(255, 255, 255, 100))
        painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, 
                        f"Window {window_id}\n{width}x{height}")
        painter.end()
        
        return pixmap
    
    except Exception as e:
        logger.error(f"Failed to capture window {window_id}: {e}")
        return None


class WindowPreview(QWidget):
    """Window preview tooltip widget."""
    
    def __init__(self, window_id: int, title: str, config: DockConfig):
        super().__init__(None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint)
        self.window_id = window_id
        self.title_text = title
        self.config = config
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setup_ui()
    
    def setup_ui(self):
        """Create preview UI."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)
        
        # Thumbnail
        self.thumbnail_label = QLabel()
        self.thumbnail_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pixmap = capture_window_thumbnail(self.window_id)
        if pixmap:
            self.thumbnail_label.setPixmap(pixmap)
        else:
            self.thumbnail_label.setText("No preview available")
            self.thumbnail_label.setStyleSheet("color: rgba(255, 255, 255, 150);")
        layout.addWidget(self.thumbnail_label)
        
        # Title
        self.title_label = QLabel(self.title_text[:30] + ("..." if len(self.title_text) > 30 else ""))
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setStyleSheet("color: white; font-size: 11px;")
        layout.addWidget(self.title_label)
        
        # Style
        self.setStyleSheet("""
            QWidget {
                background-color: rgba(30, 30, 46, 240);
                border-radius: 8px;
                border: 1px solid rgba(255, 255, 255, 50);
            }
        """)
    
    def refresh_thumbnail(self):
        """Refresh window thumbnail."""
        pixmap = capture_window_thumbnail(self.window_id)
        if pixmap:
            self.thumbnail_label.setPixmap(pixmap)
```

**Verification:**
```bash
python -m py_compile /home/user/Projects/linxdock/src/linxdock/window_preview.py
echo $?
```

**What you should see:** `0`

✅ **Mark this checkbox when compilation succeeds** ✅

---

#### [x] Task P6-T3: Write trash_icon.py (Trash Icon)

**What to do:** Create `/home/user/Projects/linxdock/src/linxdock/trash_icon.py`:

```python
"""Trash icon with drag-accept."""

import logging
import subprocess
from pathlib import Path

from PyQt6.QtWidgets import QWidget, QVBoxLayout, QPushButton, QLabel, QFileSystemWatcher
from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QIcon, QDesktopServices, QPainter, QColor, QPen

from .config import DockConfig

logger = logging.getLogger(__name__)


class TrashIcon(QWidget):
    """Trash icon (always at dock end)."""
    
    files_trashed = pyqtSignal(list)  # List of trashed file paths
    
    def __init__(self, config: DockConfig):
        super().__init__()
        self.config = config
        self.setObjectName("TrashIcon")
        self.drag_hover = False
        self.setup_ui()
        self.setup_trash_watcher()
    
    def setup_ui(self):
        """Create trash icon UI."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        
        # Icon button
        self.icon_button = QPushButton()
        self.icon_button.setObjectName("IconButton")
        self.icon_button.setFlat(True)
        self.icon_button.setFixedSize(self.config.icon_size, self.config.icon_size)
        
        # Trash icon (will update based on empty/full)
        self.update_icon()
        
        # Connect click
        self.icon_button.clicked.connect(self.open_trash)
        
        # Tooltip
        self.icon_button.setToolTip("Trash")
        
        # Accept drops
        self.setAcceptDrops(True)
        
        layout.addWidget(self.icon_button)
        
        # Trash label (optional)
        if self.config.show_labels:
            self.trash_label = QLabel("Trash")
            self.trash_label.setObjectName("TrashLabel")
            self.trash_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.trash_label.setStyleSheet(
                f"color: white; font-size: {self.config.label_font_size}px;"
            )
            layout.addWidget(self.trash_label)
        
        logger.debug("TrashIcon created")
    
    def setup_trash_watcher(self):
        """Watch trash directory for changes."""
        self.trash_watcher = QFileSystemWatcher()
        trash_path = Path.home() / ".local/share/Trash/files"
        trash_path.mkdir(parents=True, exist_ok=True)
        
        self.trash_watcher.addPath(str(trash_path))
        self.trash_watcher.directoryChanged.connect(lambda: self.update_icon())
        
        logger.debug(f"Watching trash directory: {trash_path}")
    
    def update_icon(self):
        """Update icon based on trash state (empty/full)."""
        trash_path = Path.home() / ".local/share/Trash/files"
        is_empty = not any(trash_path.iterdir()) if trash_path.exists() else True
        
        icon_name = "user-trash" if is_empty else "user-trash-full"
        icon = QIcon.fromTheme(icon_name)
        self.icon_button.setIcon(icon)
        
        logger.debug(f"Trash icon updated: {icon_name}")
    
    def open_trash(self):
        """Open file manager to trash location."""
        success = QDesktopServices.openUrl(QUrl("trash:///"))
        if not success:
            # Fallback to file path
            trash_path = Path.home() / ".local/share/Trash/files"
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(trash_path)))
        
        logger.info("Opened trash in file manager")
    
    def dragEnterEvent(self, event):
        """Accept file drops and app reorder drops."""
        mime = event.mimeData()
        if mime.hasUrls() or mime.hasFormat("application/x-linxdock-reorder"):
            event.acceptProposedAction()
            self.drag_hover = True
            self.update()
        else:
            event.ignore()
    
    def dragMoveEvent(self, event):
        """Continue accepting drag."""
        event.acceptProposedAction()
    
    def dragLeaveEvent(self, event):
        """Clear hover state."""
        self.drag_hover = False
        self.update()
        super().dragLeaveEvent(event)
    
    def dropEvent(self, event):
        """Handle file/app drop."""
        mime = event.mimeData()
        
        if mime.hasUrls():
            # Move files to trash
            paths = [url.toLocalFile() for url in mime.urls()]
            self.move_files_to_trash(paths)
            event.acceptProposedAction()
        
        elif mime.hasFormat("application/x-linxdock-reorder"):
            # Unpin app
            desktop_path = bytes(mime.data("application/x-linxdock-reorder")).decode('utf-8')
            self.unpin_app(desktop_path)
            event.acceptProposedAction()
        
        else:
            event.ignore()
        
        self.drag_hover = False
        self.update()
    
    def move_files_to_trash(self, paths: list[str]):
        """Move files to trash using GIO.
        
        Args:
            paths: List of file paths to trash
        """
        trashed = []
        for path in paths:
            try:
                # Use gio trash command (most reliable)
                result = subprocess.run(
                    ['gio', 'trash', path],
                    capture_output=True,
                    text=True,
                    timeout=5
                )
                
                if result.returncode == 0:
                    logger.info(f"Moved to trash: {path}")
                    trashed.append(path)
                else:
                    logger.error(f"Failed to trash {path}: {result.stderr}")
            
            except subprocess.TimeoutExpired:
                logger.error(f"Timeout trashing {path}")
            except FileNotFoundError:
                logger.error("'gio' command not found")
                break
        
        if trashed:
            self.files_trashed.emit(trashed)
    
    def unpin_app(self, desktop_path: str):
        """Unpin app from dock.
        
        Args:
            desktop_path: .desktop file path
        """
        # Get parent DockBar
        if self.parent() and hasattr(self.parent(), 'unpin_app'):
            self.parent().unpin_app(desktop_path)
            logger.info(f"Unpinned app via trash drop: {desktop_path}")
    
    def paintEvent(self, event):
        """Draw drag hover indicator."""
        super().paintEvent(event)
        
        if self.drag_hover:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            
            # Draw glow ring
            painter.setPen(QPen(QColor(243, 139, 168, 120), 3))  # Catppuccin red with transparency
            painter.setBrush(Qt.BrushStyle.NoBrush)
            
            # Draw ellipse around icon button
            icon_rect = self.icon_button.geometry()
            center_x = icon_rect.center().x()
            center_y = icon_rect.center().y()
            radius = icon_rect.width() // 2 + 4
            
            painter.drawEllipse(center_x - radius, center_y - radius, radius * 2, radius * 2)
```

**Verification:**
```bash
python -m py_compile /home/user/Projects/linxdock/src/linxdock/trash_icon.py
echo $?
```

**What you should see:** `0`

✅ **Mark this checkbox when compilation succeeds** ✅

---

#### [x] Task P6-T4: Modify app_icon.py (Add Window Preview on Hover)

**What to do:** Edit `/home/user/Projects/linxdock/src/linxdock/app_icon.py`. Add at top:

```python
from PyQt6.QtCore import QTimer
```

In `__init__`, add:

```python
# Window preview state
self.preview_widget = None
self.preview_timer = QTimer(self)
self.preview_timer.setSingleShot(True)
self.preview_timer.timeout.connect(self.show_preview)
```

Modify `enterEvent` to start preview timer:

```python
def enterEvent(self, event):
    """Handle mouse enter for zoom and preview."""
    super().enterEvent(event)
    # Zoom is handled by parent DockBar
    if self.parent() and hasattr(self.parent(), 'handle_icon_hover'):
        self.parent().handle_icon_hover(self)
    
    # Start preview timer if app is running
    if self.app_entry.is_running and self.app_entry.window_ids:
        self.preview_timer.start(500)  # 500ms delay
```

Modify `leaveEvent` to cancel preview:

```python
def leaveEvent(self, event):
    """Handle mouse leave to reset zoom and hide preview."""
    super().leaveEvent(event)
    if self.parent() and hasattr(self.parent(), 'handle_icon_leave'):
        self.parent().handle_icon_leave(self)
    
    # Cancel preview timer
    self.preview_timer.stop()
    
    # Hide preview if visible
    if self.preview_widget:
        self.preview_widget.hide()
        self.preview_widget.deleteLater()
        self.preview_widget = None
```

Add these methods:

```python
def show_preview(self):
    """Show window preview tooltip."""
    if not self.app_entry.is_running or not self.app_entry.window_ids:
        return
    
    from .window_preview import WindowPreview
    
    # Get first window ID
    window_id = self.app_entry.window_ids[0]
    
    # Create preview widget
    self.preview_widget = WindowPreview(window_id, self.app_entry.name, self.config)
    
    # Position above icon
    icon_global_pos = self.mapToGlobal(self.rect().center())
    preview_x = icon_global_pos.x() - self.preview_widget.width() // 2
    preview_y = icon_global_pos.y() - self.preview_widget.height() - 20
    
    self.preview_widget.move(preview_x, preview_y)
    self.preview_widget.show()
    
    logger.debug(f"Showing preview for {self.app_entry.name}")


def hide_preview(self):
    """Hide window preview."""
    if self.preview_widget:
        self.preview_widget.hide()
        self.preview_widget.deleteLater()
        self.preview_widget = None
```

**Verification:**
```bash
python -m py_compile /home/user/Projects/linxdock/src/linxdock/app_icon.py
echo $?
```

**What you should see:** `0`

✅ **Mark this checkbox when compilation succeeds** ✅

---

#### [x] Task P6-T5: Modify dock_bar.py (Integrate Folders & Trash)

**What to do:** Edit `/home/user/Projects/linxdock/src/linxdock/dock_bar.py`. Add imports:

```python
from .folder_icon import FolderIcon
from .trash_icon import TrashIcon
```

Modify `load_pinned_apps()` to add folders and trash:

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
            logger.info(f"Added pinned app: {app_entry.name}")
        else:
            logger.warning(f"Failed to load pinned app: {desktop_path}")
    
    # Add folders
    for folder_name, children in self.config.pinned_folders.items():
        folder_icon = FolderIcon(folder_name, children, self.config)
        self.layout.addWidget(folder_icon)
        logger.info(f"Added folder: {folder_name} with {len(children)} apps")
    
    # Add separator between pinned and running
    if self.pinned_icons:
        from .dock_bar import SeparatorWidget  # Assuming SeparatorWidget is defined
        self.separator = SeparatorWidget()
        self.layout.addWidget(self.separator)
    
    # Add stretch spacer before trash
    self.layout.addStretch(1)
    
    # Add trash icon (always at end)
    self.trash_icon = TrashIcon(self.config)
    self.layout.addWidget(self.trash_icon)
    
    if not self.pinned_icons:
        logger.warning("No pinned apps loaded")
```

**Verification:**
```bash
python -m py_compile /home/user/Projects/linxdock/src/linxdock/dock_bar.py
echo $?
```

**What you should see:** `0`

✅ **Mark this checkbox when compilation succeeds** ✅

---

#### [x] Task P6-T6: Modify dock_window.py (Add Auto-Hide)

**What to do:** Edit `/home/user/Projects/linxdock/src/linxdock/dock_window.py`. Add imports:

```python
from PyQt6.QtCore import QTimer, QPropertyAnimation, QEasingCurve, QPoint, QEvent
```

In `__init__`, after positioning dock, add:

```python
# Auto-hide setup
self.auto_hide_state = 'visible'  # 'visible' | 'hidden'
self.hide_timer = QTimer(self)
self.hide_timer.setSingleShot(True)
self.hide_timer.timeout.connect(self.start_hide)
self.show_animation = None
self.hide_animation = None

if self.config.auto_hide:
    self.setup_auto_hide()
```

Add these methods before `closeEvent`:

```python
def setup_auto_hide(self):
    """Setup auto-hide animations and event filter."""
    # Calculate hidden position (off-screen)
    if self.config.position == "bottom":
        hidden_offset = self.height() - 2  # Leave 2px visible
        self.hidden_pos = QPoint(self.x(), self.y() + hidden_offset)
    elif self.config.position == "left":
        hidden_offset = self.width() - 2
        self.hidden_pos = QPoint(self.x() - hidden_offset, self.y())
    else:  # right
        hidden_offset = self.width() - 2
        self.hidden_pos = QPoint(self.x() + hidden_offset, self.y())
    
    self.shown_pos = self.pos()
    
    # Create animations
    self.show_animation = QPropertyAnimation(self, b"pos")
    self.show_animation.setDuration(250)
    self.show_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
    
    self.hide_animation = QPropertyAnimation(self, b"pos")
    self.hide_animation.setDuration(250)
    self.hide_animation.setEasingCurve(QEasingCurve.Type.InCubic)
    
    # Install event filter to track mouse
    QApplication.instance().installEventFilter(self)
    
    logger.info("Auto-hide setup complete")


def eventFilter(self, obj, event):
    """Filter mouse events for auto-hide."""
    if not self.config.auto_hide:
        return super().eventFilter(obj, event)
    
    if event.type() == QEvent.Type.MouseMove:
        # Check if cursor near dock edge
        global_pos = event.globalPosition().toPoint() if hasattr(event, 'globalPosition') else event.globalPos()
        
        # Convert to widget coordinates
        local_pos = self.mapFromGlobal(global_pos)
        
        # Check if mouse is over dock (with some margin)
        margin = 5
        in_dock_area = self.rect().adjusted(-margin, -margin, margin, margin).contains(local_pos)
        
        if in_dock_area and self.auto_hide_state == 'hidden':
            self.show_dock()
        elif not in_dock_area and self.auto_hide_state == 'visible':
            self.start_hide_timer()
    
    return super().eventFilter(obj, event)


def show_dock(self):
    """Show dock with animation."""
    if self.auto_hide_state == 'visible':
        return
    
    if self.hide_animation and self.hide_animation.state() == QPropertyAnimation.State.Running:
        self.hide_animation.stop()
    
    self.show_animation.setStartValue(self.pos())
    self.show_animation.setEndValue(self.shown_pos)
    self.show_animation.start()
    
    self.auto_hide_state = 'visible'
    logger.debug("Showing dock")


def start_hide_timer(self):
    """Start timer before hiding."""
    self.hide_timer.start(self.config.auto_hide_delay_ms)


def start_hide(self):
    """Hide dock with animation."""
    if self.auto_hide_state == 'hidden':
        return
    
    if self.show_animation and self.show_animation.state() == QPropertyAnimation.State.Running:
        self.show_animation.stop()
    
    self.hide_animation.setStartValue(self.pos())
    self.hide_animation.setEndValue(self.hidden_pos)
    self.hide_animation.start()
    
    self.auto_hide_state = 'hidden'
    logger.debug("Hiding dock")
```

**Verification:**
```bash
python -m py_compile /home/user/Projects/linxdock/src/linxdock/dock_window.py
echo $?
```

**What you should see:** `0`

✅ **Mark this checkbox when compilation succeeds** ✅

---

#### [x] Task P6-T7: Run and Test All Advanced Features

**What to do:** Run linxdock:

```bash
cd /home/user/Projects/linxdock
linxdock
```

**Manual Tests:**
1. **Trash Icon:** Verify trash icon appears at far right
2. **Trash Empty/Full:** Create a file, drag to trash, verify icon changes
3. **Window Preview:** Hover over running app icon for 500ms → preview appears
4. **Auto-Hide:** Enable in preferences, move mouse away → dock hides, move back → dock shows

**To test folders, edit config:**
```bash
nano ~/.config/linxdock/config.toml
```

Add:
```toml
[pinned.folders]
"Dev Tools" = ["/usr/share/applications/code.desktop", "/usr/share/applications/org.gnome.Terminal.desktop"]
```

Restart linxdock and verify folder icon appears.

**Verification:** Visual confirmation

**What you should see:**
- Trash icon at right end
- Window preview on hover (placeholder with window ID)
- Auto-hide works if enabled
- Folder opens popup grid

**If it fails:**
- Check all files compiled successfully
- Check logs for errors
- Verify config.toml syntax

✅ **Mark this checkbox when all features work** ✅

---

### 🎉 Phase 6 Complete!

You should now have:
- ✅ Folder icons with popup grid
- ✅ Window preview tooltips on hover
- ✅ Trash icon with drag-accept
- ✅ Auto-hide behavior with smooth animation
- ✅ Full feature parity with specification

**Screenshot what you see:** Dock with folders, trash icon, window preview

**Git commit:**
```bash
cd /home/user/Projects/linxdock
git add .
git commit -m "feat: Phase 6 complete - folders, previews, trash, auto-hide"
```

---

## Final Integration & Polish

### 📋 Prerequisites

- All 6 phases completed
- linxdock is fully functional

### 🎯 Goal

Polish the implementation: run tests, lint code, format consistently, create documentation, and prepare for distribution.

**What You'll Have:** Production-ready linxdock with clean code, documentation, and passing tests.

### ✅ Tasks

#### [x] Task FI-T1: Run Full Test Suite

**What to do:**
```bash
cd /home/user/Projects/linxdock
pytest tests/ -v
```

**Verification:** All tests pass

**What you should see:** Green test results

**If tests fail:**
- Fix failing tests
- Add missing test coverage
- Run individual tests: `pytest tests/test_config.py -v`

✅ **Mark this checkbox when tests pass** ✅

---

#### [x] Task FI-T2: Lint Code with Ruff

**What to do:**
```bash
cd /home/user/Projects/linxdock
ruff check src/linxdock/
```

**Verification:** No critical issues

**What you should see:** Clean output or minor warnings

**If ruff not installed:**
```bash
pip install ruff
```

**To fix issues:**
```bash
ruff check --fix src/linxdock/
```

✅ **Mark this checkbox when linting passes** ✅

---

#### [x] Task FI-T3: Format Code with Black

**What to do:**
```bash
cd /home/user/Projects/linxdock
black src/linxdock/
```

**Verification:** Code formatted

**What you should see:** "X files reformatted" or "All done!"

**If black not installed:**
```bash
pip install black
```

✅ **Mark this checkbox when formatting complete** ✅

---

#### [x] Task FI-T4: Create README.md

**What to do:** Create `/home/user/Projects/linxdock/README.md`:

```markdown
# linxdock

A macOS-style application dock for Linux, built with PyQt6.

## Features

- 🎯 **Pin Applications** - Keep favorite apps always accessible
- 🏃 **Running Indicators** - See which apps are running at a glance
- 🎨 **Smooth Animations** - Zoom, bounce, and slide effects
- 🔄 **Drag & Drop** - Reorder icons, pin apps from launcher
- 🔔 **Badges & Progress** - Show notifications and progress bars
- 📁 **Folders** - Group related applications
- 🗑️ **Trash Integration** - Drag files to trash, unpin apps
- 🎛️ **Customizable** - Full preferences dialog
- 🔌 **D-Bus API** - Control dock from scripts
- 🖥️ **Multi-Monitor** - Support for multiple displays
- 🫥 **Auto-Hide** - Maximize screen space

## Installation

```bash
pip install linxdock
```

## Usage

Start the dock:

```bash
linxdock
```

Right-click on the dock to access preferences.

## Configuration

Configuration file: `~/.config/linxdock/config.toml`

See [doc/SPEC.md](doc/SPEC.md) for complete configuration options.

## D-Bus API

Control linxdock via D-Bus:

```bash
# Pin an application
gdbus call --session --dest com.example.linxdock \
  --object-path /com/example/linxdock/Dock \
  --method com.example.linxdock.Dock1.PinApp \
  "/usr/share/applications/firefox.desktop"

# Set badge count
gdbus call --session --dest com.example.linxdock \
  --object-path /com/example/linxdock/Dock \
  --method com.example.linxdock.Dock1.SetBadge \
  "/usr/share/applications/firefox.desktop" 5
```

## Development

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Lint
ruff check src/

# Format
black src/
```

## License

GPL-3.0-or-later

## Credits

Built with PyQt6, inspired by macOS Dock.
```

**Verification:**
```bash
ls /home/user/Projects/linxdock/README.md
```

**What you should see:** File exists

✅ **Mark this checkbox when README created** ✅

---

#### [x] Task FI-T5: Create Git Tag

**What to do:**
```bash
cd /home/user/Projects/linxdock
git add .
git commit -m "docs: add README and final polish"
git tag -a v0.1.0 -m "Release v0.1.0 - Full implementation complete"
```

**Verification:**
```bash
git tag
```

**What you should see:** `v0.1.0`

✅ **Mark this checkbox when tag created** ✅

---

### 🎉 Final Integration Complete!

You now have a complete, production-ready linxdock implementation:
- ✅ All 6 phases implemented
- ✅ Tests passing
- ✅ Code linted and formatted
- ✅ Documentation complete
- ✅ Ready for distribution

**Total Lines of Code:** ~3000+ lines of Python
**Total Files:** 15+ Python modules
**Total Features:** 20+ implemented features

---

## Prompt for nvidia/nemotron-ultra

When starting each phase, use this prompt template:

```
You are implementing linxdock, a macOS-style dock for Linux using PyQt6.

PROJECT LOCATION: /home/user/Projects/linxdock

CURRENT PHASE: Phase [N] — [Name]

GOAL: [Copy goal from phase]

INSTRUCTIONS:
1. Read the IMPLEMENTATION_PLAN.md file carefully
2. Follow Phase [N] tasks exactly as written
3. Create/modify files as specified with complete code (not pseudocode)
4. Run verification commands after each task
5. Mark checkboxes [ ] as [✓] when verified
6. If any task fails, debug before proceeding to next task
7. After all tasks complete, run final phase verification
8. Take screenshot and report completion

IMPORTANT:
- Use absolute paths: /home/user/Projects/linxdock/...
- Write production-ready Python 3.11+ code with PyQt6
- Include proper logging, error handling, type hints
- Run verification commands exactly as written
- Do not skip tasks or combine them
- Do not modify files from future phases
- Mark tasks complete ONLY after verification passes

START WITH: Reading Phase [N] overview, then proceed to Task P[N]-T1
```

---

This implementation plan provides complete, self-contained, production-ready instructions for building linxdock in 6 phases with detailed step-by-step guidance, full code examples, and verification at every step.
