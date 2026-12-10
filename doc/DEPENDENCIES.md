# linxdock Dependencies

This document provides complete dependency information including versions, purposes, installation commands, and the pyproject.toml configuration.

## Table of Contents

1. [Runtime Dependencies](#runtime-dependencies)
2. [Optional Dependencies](#optional-dependencies)
3. [Development Dependencies](#development-dependencies)
4. [System Libraries](#system-libraries)
5. [Installation Commands](#installation-commands)
6. [pyproject.toml](#pyprojecttoml)

## Runtime Dependencies

All packages required to run linxdock:

| Package | Version | Purpose | pip Name | Arch Package | Debian/Ubuntu Package | Fedora Package |
|---------|---------|---------|----------|--------------|----------------------|----------------|
| **PyQt6** | >=6.4.0 | GUI framework (widgets, layouts, events) | `PyQt6` | `python-pyqt6` | `python3-pyqt6` | `python3-qt6` |
| **PyQt6-Qt6** | >=6.4.0 | Qt6 runtime libraries (bundled with PyQt6) | `PyQt6-Qt6` | (bundled) | (bundled) | (bundled) |
| **pyxdg** | >=0.28 | XDG directory paths, .desktop file parsing | `pyxdg` | `python-pyxdg` | `python3-xdg` | `python3-pyxdg` |
| **python-xlib** | >=0.33 | X11 window management (EWMH, window lists) | `python-xlib` | `python-xlib` | `python3-xlib` | `python3-xlib` |
| **dbus-python** | >=1.3.2 | D-Bus IPC (session bus communication) | `dbus-python` | `python-dbus` | `python3-dbus` | `python3-dbus` |
| **watchdog** | >=3.0.0 | Config file monitoring (auto-reload) | `watchdog` | `python-watchdog` | `python3-watchdog` | `python3-watchdog` |
| **tomli** | >=2.0.0 | TOML parsing (Python <3.11 only) | `tomli` | `python-tomli` | `python3-tomli` | `python3-tomli` |
| **tomli-w** | >=1.0.0 | TOML writing (all Python versions) | `tomli-w` | `python-tomli-w` | `python3-tomli-w` | `python3-tomli-w` |

### Detailed Package Information

#### PyQt6 (GUI Framework)

**Version:** 6.4.0 or later  
**License:** GPL v3 / Commercial  
**Purpose:**
- Core GUI framework: `QApplication`, `QMainWindow`, `QWidget`
- Layouts: `QHBoxLayout`, `QVBoxLayout`, `QFormLayout`, `QGridLayout`
- Widgets: `QPushButton`, `QLabel`, `QSlider`, `QSpinBox`, etc.
- Events: Mouse, keyboard, drag-drop handling
- Graphics: `QPainter`, `QPixmap`, `QIcon`
- D-Bus: `QDBusConnection`, `QDBusAbstractAdaptor` (via PyQt6.QtDBus)
- Animations: `QPropertyAnimation`, `QSequentialAnimationGroup`

**Why This Version:** 6.4+ includes critical bug fixes for frameless windows and D-Bus on Wayland.

**Installation:**
```bash
pip install 'PyQt6>=6.4.0'
```

#### pyxdg (XDG Standards)

**Version:** 0.28 or later  
**License:** LGPL v2  
**Purpose:**
- Parse `.desktop` files (Desktop Entry Specification)
- Resolve XDG base directories: `XDG_CONFIG_HOME`, `XDG_DATA_DIRS`, etc.
- Find application icons in icon themes
- Access trash directory

**Key Classes:**
- `xdg.DesktopEntry.DesktopEntry`: Parse .desktop files
- `xdg.BaseDirectory`: Get XDG paths
- `xdg.IconTheme`: Resolve icon names to paths

**Installation:**
```bash
pip install 'pyxdg>=0.28'
```

#### python-xlib (X11 Protocol)

**Version:** 0.33 or later  
**License:** LGPL v2.1  
**Purpose:**
- Query X11 display server for running windows
- Read EWMH properties: `_NET_CLIENT_LIST`, `_NET_WM_NAME`, `_NET_WM_CLASS`
- Set window properties: `_NET_WM_STRUT_PARTIAL` (reserve screen space)
- Capture window thumbnails (via Composite extension)

**Key Modules:**
- `Xlib.display.Display`: Connect to X server
- `Xlib.X`: X11 constants
- `Xlib.protocol.event`: X11 events

**X11 vs Wayland:** This package is **X11 only**. Wayland support requires different approach (wlroots protocol or compositor-specific APIs).

**Installation:**
```bash
pip install 'python-xlib>=0.33'
```

#### dbus-python (D-Bus IPC)

**Version:** 1.3.2 or later  
**License:** MIT / AFL  
**Purpose:**
- Inter-process communication via D-Bus session bus
- Used by linxpad to call linxdock API
- Used by linxdock to listen for Unity LauncherEntry signals

**Key Classes:**
- `dbus.SessionBus`: Connect to session bus
- `dbus.Interface`: Call D-Bus methods
- `dbus.service.Object`: Implement D-Bus service

**Note:** PyQt6 also includes QtDBus, which we use for the linxdock D-Bus service. `dbus-python` is optional for client code but recommended for compatibility.

**Installation:**
```bash
pip install 'dbus-python>=1.3.2'
```

#### watchdog (File Monitoring)

**Version:** 3.0.0 or later  
**License:** Apache 2.0  
**Purpose:**
- Monitor `~/.config/linxdock/config.toml` for changes
- Trigger auto-reload when config edited externally

**Alternative:** Could use `QFileSystemWatcher` from PyQt6, but watchdog is more robust across platforms.

**Installation:**
```bash
pip install 'watchdog>=3.0.0'
```

#### tomli / tomli-w (TOML Parsing)

**Version:** tomli >=2.0.0, tomli-w >=1.0.0  
**License:** MIT  
**Purpose:**
- Parse TOML configuration files
- Write TOML configuration files

**Python Version Notes:**
- Python 3.11+: `tomllib` in stdlib (reading only), still need `tomli-w` for writing
- Python 3.10 and earlier: Need both `tomli` (read) and `tomli-w` (write)

**Installation:**
```bash
# Python 3.11+
pip install 'tomli-w>=1.0.0'

# Python 3.10 and earlier
pip install 'tomli>=2.0.0' 'tomli-w>=1.0.0'
```

## Optional Dependencies

Packages that enhance functionality but aren't required:

| Package | Version | Purpose | Installation |
|---------|---------|---------|--------------|
| **python-wnck** | >=3.0 | Alternative window manager (X11, using libwnck) | `pip install python-wnck` |
| **PyQt6-WebEngine** | >=6.4.0 | Render window previews using web engine | `pip install PyQt6-WebEngine` |
| **Pillow** | >=9.0 | Image manipulation for window thumbnails | `pip install Pillow` |

### When to Use Optional Dependencies

- **python-wnck:** Use if python-xlib doesn't work with your window manager
- **PyQt6-WebEngine:** Use for richer window preview rendering (heavier dependency)
- **Pillow:** Use for advanced image processing (resize, crop thumbnails)

## Development Dependencies

Packages needed for development, testing, and linting:

| Package | Version | Purpose | Installation |
|---------|---------|---------|--------------|
| **pytest** | >=7.0 | Test framework | `pip install pytest` |
| **pytest-qt** | >=4.2 | PyQt6 testing utilities | `pip install pytest-qt` |
| **pytest-cov** | >=4.0 | Code coverage reporting | `pip install pytest-cov` |
| **hypothesis** | >=6.0 | Property-based testing | `pip install hypothesis` |
| **ruff** | >=0.1.0 | Fast Python linter (replaces flake8, isort) | `pip install ruff` |
| **black** | >=23.0 | Code formatter | `pip install black` |
| **mypy** | >=1.0 | Static type checker | `pip install mypy` |
| **build** | latest | Build wheel packages | `pip install build` |
| **twine** | latest | Upload packages to PyPI | `pip install twine` |

### Development Workflow

```bash
# Run tests
pytest

# Run tests with coverage
pytest --cov=linxdock --cov-report=html

# Run specific test file
pytest tests/test_config.py -v

# Lint code
ruff check src/

# Format code
black src/ tests/

# Type check
mypy src/

# Build package
python -m build

# Check package before upload
twine check dist/*
```

## System Libraries

Non-Python dependencies (C libraries) required by Python packages:

| Library | Purpose | Required By | Arch Package | Debian/Ubuntu Package | Fedora Package |
|---------|---------|-------------|--------------|----------------------|----------------|
| **Qt6** | GUI toolkit | PyQt6 | `qt6-base` | `libqt6core6` | `qt6-qtbase` |
| **D-Bus** | IPC system | dbus-python, QtDBus | `dbus` | `dbus` | `dbus` |
| **libX11** | X11 client library | python-xlib | `libx11` | `libx11-6` | `libX11` |
| **libxcb** | X protocol C binding | PyQt6 (X11) | `libxcb` | `libxcb1` | `libxcb` |
| **libXcomposite** | X Composite extension | Window previews | `libxcomposite` | `libxcomposite1` | `libXcomposite` |
| **libXdamage** | X Damage extension | Window previews | `libxdamage` | `libxdamage1` | `libXdamage` |
| **GLib** | Low-level core library | dbus-python | `glib2` | `libglib2.0-0` | `glib2` |

### System Library Installation

**Arch Linux:**
```bash
sudo pacman -S qt6-base dbus libx11 libxcb libxcomposite libxdamage glib2
```

**Debian/Ubuntu:**
```bash
sudo apt install libqt6core6 libqt6gui6 libqt6widgets6 dbus libx11-6 libxcb1 libxcomposite1 libxdamage1 libglib2.0-0
```

**Fedora:**
```bash
sudo dnf install qt6-qtbase dbus libX11 libxcb libXcomposite libXdamage glib2
```

**Note:** Most of these are likely already installed on a typical Linux desktop.

## Installation Commands

Complete installation commands for different scenarios:

### End User Installation (via pip)

```bash
# Create virtual environment (recommended)
python -m venv ~/.local/share/linxdock-venv
source ~/.local/share/linxdock-venv/bin/activate

# Install linxdock
pip install linxdock

# Or install from local directory
cd /home/user/Projects/linxdock
pip install .
```

### Development Installation

```bash
# Clone repository
cd /home/user/Projects/linxdock

# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install in editable mode with dev dependencies
pip install -e ".[dev]"

# Run linxdock from source
linxdock

# Or run directly
python -m linxdock.main
```

### System-Wide Installation (Arch Linux)

```bash
# Install system dependencies
sudo pacman -S python python-pyqt6 python-dbus python-xlib python-pyxdg python-watchdog python-tomli python-tomli-w

# Install linxdock
cd /home/user/Projects/linxdock
sudo pip install --system .

# Or create a PKGBUILD for AUR
makepkg -si
```

### System-Wide Installation (Debian/Ubuntu)

```bash
# Install system dependencies
sudo apt install python3 python3-pip python3-pyqt6 python3-dbus python3-xlib python3-xdg python3-watchdog

# Install remaining dependencies via pip
sudo pip3 install tomli tomli-w

# Install linxdock
cd /home/user/Projects/linxdock
sudo pip3 install .
```

### System-Wide Installation (Fedora)

```bash
# Install system dependencies
sudo dnf install python3 python3-pip python3-qt6 python3-dbus python3-xlib python3-pyxdg python3-watchdog

# Install remaining dependencies via pip
sudo pip3 install tomli tomli-w

# Install linxdock
cd /home/user/Projects/linxdock
sudo pip3 install .
```

## pyproject.toml

Complete `pyproject.toml` configuration file:

```toml
# /home/user/Projects/linxdock/pyproject.toml

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "linxdock"
version = "0.1.0"
description = "A macOS-style dock panel for Linux"
readme = "README.md"
license = { text = "GPL-3.0-or-later" }
authors = [
    { name = "linxdock contributors", email = "linxdock@example.com" }
]
keywords = ["dock", "panel", "launcher", "linux", "desktop", "pyqt6"]
classifiers = [
    "Development Status :: 3 - Alpha",
    "Intended Audience :: End Users/Desktop",
    "License :: OSI Approved :: GNU General Public License v3 or later (GPLv3+)",
    "Operating System :: POSIX :: Linux",
    "Programming Language :: Python :: 3",
    "Programming Language :: Python :: 3.11",
    "Programming Language :: Python :: 3.12",
    "Topic :: Desktop Environment",
    "Environment :: X11 Applications :: Qt",
]
requires-python = ">=3.11"
dependencies = [
    "PyQt6>=6.4.0",
    "pyxdg>=0.28",
    "python-xlib>=0.33",
    "dbus-python>=1.3.2",
    "watchdog>=3.0.0",
    "tomli>=2.0.0 ; python_version < '3.11'",
    "tomli-w>=1.0.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=7.0",
    "pytest-qt>=4.2",
    "pytest-cov>=4.0",
    "hypothesis>=6.0",
    "ruff>=0.1.0",
    "black>=23.0",
    "mypy>=1.0",
    "build",
    "twine",
]
optional = [
    "python-wnck>=3.0",
    "PyQt6-WebEngine>=6.4.0",
    "Pillow>=9.0",
]

[project.urls]
Homepage = "https://github.com/apapamarkou/linxdock"
Documentation = "https://github.com/apapamarkou/linxdock/blob/main/README.md"
Repository = "https://github.com/apapamarkou/linxdock.git"
Issues = "https://github.com/apapamarkou/linxdock/issues"

[project.scripts]
linxdock = "linxdock.main:main"

[tool.hatch.build.targets.wheel]
packages = ["src/linxdock"]

[tool.hatch.build.targets.sdist]
include = [
    "/src",
    "/tests",
    "/README.md",
    "/LICENSE",
    "/pyproject.toml",
]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-v --tb=short"
pythonpath = ["src"]
filterwarnings = [
    "error",
    "ignore::DeprecationWarning",
]

[tool.coverage.run]
source = ["src/linxdock"]
omit = [
    "tests/*",
    "*/site-packages/*",
]

[tool.coverage.report]
exclude_lines = [
    "pragma: no cover",
    "def __repr__",
    "if __name__ == .__main__.:",
    "raise NotImplementedError",
    "if TYPE_CHECKING:",
]

[tool.ruff]
src = ["src"]
line-length = 100
target-version = "py311"

[tool.ruff.lint]
select = [
    "E",   # pycodestyle errors
    "F",   # pyflakes
    "W",   # pycodestyle warnings
    "I",   # isort
    "UP",  # pyupgrade
    "B",   # flake8-bugbear
    "C4",  # flake8-comprehensions
    "DTZ", # flake8-datetimez
    "T10", # flake8-debugger
    "PL",  # pylint
]
ignore = [
    "E501",   # line too long (handled by black)
    "PLR0913", # too many arguments
    "PLR2004", # magic value comparison
]

[tool.ruff.lint.per-file-ignores]
"tests/*" = ["PLR2004"]

[tool.black]
line-length = 100
target-version = ["py311"]
include = '\.pyi?$'
extend-exclude = '''
/(
  # directories
  \.eggs
  | \.git
  | \.hg
  | \.mypy_cache
  | \.tox
  | \.venv
  | build
  | dist
)/
'''

[tool.mypy]
python_version = "3.11"
warn_return_any = true
warn_unused_configs = true
disallow_untyped_defs = false  # Gradually enable
disallow_incomplete_defs = false
check_untyped_defs = true
no_implicit_optional = true
warn_redundant_casts = true
warn_unused_ignores = true
warn_no_return = true
warn_unreachable = true
strict_equality = true

[[tool.mypy.overrides]]
module = [
    "xdg.*",
    "Xlib.*",
    "dbus.*",
]
ignore_missing_imports = true
```

### Key Sections Explained

**`[build-system]`:** Uses hatchling (modern, fast build backend)

**`[project]`:** Core metadata and dependencies
- `requires-python = ">=3.11"`: Minimum Python version
- `dependencies`: Runtime requirements
- `optional-dependencies.dev`: Development tools
- `optional-dependencies.optional`: Enhanced features

**`[project.scripts]`:** Creates `linxdock` command that runs `main()` function

**`[tool.hatch.build.targets.wheel]`:** Package src/linxdock directory

**`[tool.pytest.ini_options]`:** Test configuration
- `testpaths`: Where to find tests
- `pythonpath`: Add src to import path

**`[tool.ruff]`:** Linter configuration
- Fast Python linter (replaces flake8, isort, pyupgrade)
- 100 character line length (matches black)
- Select specific rule sets

**`[tool.black]`:** Code formatter configuration
- 100 character line length
- Python 3.11 target

**`[tool.mypy]`:** Type checker configuration
- Python 3.11 syntax
- Gradually enable strict mode
- Ignore missing type stubs for third-party libraries

## Dependency Resolution

### Conflict Resolution

If you encounter dependency conflicts:

```bash
# 1. Update pip
python -m pip install --upgrade pip

# 2. Use pip's dependency resolver
pip install --upgrade --upgrade-strategy eager linxdock

# 3. If still conflicts, create clean environment
python -m venv new_venv
source new_venv/bin/activate
pip install linxdock
```

### Minimal Installation

For resource-constrained systems, install only core dependencies:

```bash
pip install PyQt6 pyxdg python-xlib dbus-python tomli tomli-w
# Then install linxdock from source without dependencies
pip install --no-deps /home/user/Projects/linxdock
```

### Offline Installation

For systems without internet access:

```bash
# On internet-connected machine, download all wheels
pip download linxdock -d /tmp/linxdock-deps

# Transfer /tmp/linxdock-deps to offline machine
# On offline machine:
pip install --no-index --find-links=/tmp/linxdock-deps linxdock
```

---

This dependency documentation provides everything needed to install and develop linxdock on any Linux distribution.
