# linxdock Dependencies

> See also: [README — Requirements section](../README.md#requirements) · [Architecture](ARCHITECTURE.md)

This document lists all dependencies for linxdock, their versions, purposes, and installation instructions.

## Table of Contents

1. [Runtime Dependencies](#runtime-dependencies)
2. [Development Dependencies](#development-dependencies)
3. [System Libraries](#system-libraries)
4. [Installation Commands](#installation-commands)
5. [pyproject.toml](#pyprojecttoml)

## Runtime Dependencies

| Package | Version | Purpose | pip Name | Arch Package | Debian/Ubuntu Package | Fedora Package |
|---------|---------|---------|----------|--------------|----------------------|----------------|
| **PyQt6** | >=6.4.0 | GUI framework; also provides QtDBus for D-Bus IPC | `PyQt6` | `python-pyqt6` | `python3-pyqt6` | `python3-qt6` |
| **pyxdg** | >=0.28 | XDG directory paths and `.desktop` file parsing | `pyxdg` | `python-pyxdg` | `python3-xdg` | `python3-pyxdg` |
| **python-xlib** | >=0.33 | X11 window management (EWMH, window lists, struts) | `python-xlib` | `python-xlib` | `python3-xlib` | `python3-xlib` |
| **tomli-w** | >=1.0.0 | TOML configuration writing | `tomli-w` | `python-tomli-w` | `python3-tomli-w` | `python3-tomli-w` |

**Note:** Python 3.11+ stdlib includes `tomllib` for reading TOML; `tomli-w` covers writing for all supported versions. D-Bus communication uses `PyQt6.QtDBus` — no separate `dbus-python` package is required. Config file monitoring uses `QFileSystemWatcher` from PyQt6 — no `watchdog` package is required.

### Detailed Package Information

#### PyQt6 (GUI Framework + D-Bus)

**Version:** 6.4.0 or later  
**License:** GPL v3 / Commercial  
**Purpose:**
- Core GUI framework: `QApplication`, `QMainWindow`, `QWidget`
- Layouts: `QHBoxLayout`, `QVBoxLayout`, `QFormLayout`, `QGridLayout`
- Widgets: `QPushButton`, `QLabel`, `QSlider`, `QSpinBox`, etc.
- Events: Mouse, keyboard, drag-and-drop handling
- Graphics: `QPainter`, `QPixmap`, `QIcon`
- D-Bus IPC: `QDBusConnection`, `QDBusAbstractAdaptor` (via `PyQt6.QtDBus`)
- Animations: `QPropertyAnimation`, `QSequentialAnimationGroup`
- File monitoring: `QFileSystemWatcher` (config auto-reload)

**Why This Version:** 6.4+ includes critical bug fixes for frameless windows and D-Bus on Wayland.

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
- Access trash directory paths

**Key classes:** `xdg.DesktopEntry.DesktopEntry`, `xdg.BaseDirectory`, `xdg.IconTheme`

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

**X11 vs Wayland:** This package is X11 only. On Wayland, the compositor-specific or wlroots protocol is used instead.

```bash
pip install 'python-xlib>=0.33'
```

#### tomli-w (TOML Writing)

**Version:** 1.0.0 or later  
**License:** MIT  
**Purpose:** Write TOML configuration files. Reading is handled by the Python 3.11+ stdlib `tomllib`.

```bash
pip install 'tomli-w>=1.0.0'
```

## Development Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| **pytest** | >=7.0 | Test framework |
| **pytest-qt** | >=4.2 | PyQt6 testing utilities |
| **pytest-cov** | >=4.0 | Code coverage reporting |
| **ruff** | latest | Fast Python linter (replaces flake8, isort) |
| **black** | latest | Code formatter |

```bash
# Install all dev dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Run tests with coverage
pytest --cov=linxdock --cov-report=html

# Lint
ruff check src/

# Format
black src/ tests/
```

## System Libraries

Non-Python C libraries required at runtime:

| Library | Purpose | Required By | Arch | Debian/Ubuntu | Fedora |
|---------|---------|-------------|------|---------------|--------|
| **Qt6** | GUI toolkit | PyQt6 | `qt6-base` | `libqt6core6` | `qt6-qtbase` |
| **D-Bus** | IPC system | PyQt6.QtDBus | `dbus` | `dbus` | `dbus` |
| **libX11** | X11 client library | python-xlib | `libx11` | `libx11-6` | `libX11` |
| **libxcb** | X protocol C binding | PyQt6 (X11) | `libxcb` | `libxcb1` | `libxcb` |
| **libXcomposite** | X Composite extension | Window previews | `libxcomposite` | `libxcomposite1` | `libXcomposite` |
| **libXdamage** | X Damage extension | Window previews | `libxdamage` | `libxdamage1` | `libXdamage` |

**Arch Linux:**
```bash
sudo pacman -S qt6-base dbus libx11 libxcb libxcomposite libxdamage
```

**Debian/Ubuntu:**
```bash
sudo apt install libqt6core6 libqt6gui6 libqt6widgets6 dbus libx11-6 libxcb1 libxcomposite1 libxdamage1
```

**Fedora:**
```bash
sudo dnf install qt6-qtbase dbus libX11 libxcb libXcomposite libXdamage
```

Most of these are already installed on a typical Linux desktop.

## Installation Commands

### End User (via pip)

```bash
python -m venv ~/.local/share/linxdock-venv
source ~/.local/share/linxdock-venv/bin/activate
pip install linxdock
```

### Development

```bash
cd /path/to/linxdock
python -m venv venv
source venv/bin/activate
pip install -e ".[dev]"
```

### System-Wide (Arch Linux)

```bash
sudo pacman -S python python-pyqt6 python-xlib python-pyxdg python-tomli-w
cd /path/to/linxdock
sudo pip install --system .
```

### System-Wide (Debian/Ubuntu)

```bash
sudo apt install python3 python3-pip python3-pyqt6 python3-xlib python3-xdg
sudo pip3 install tomli-w
cd /path/to/linxdock
sudo pip3 install .
```

### System-Wide (Fedora)

```bash
sudo dnf install python3 python3-pip python3-qt6 python3-xlib python3-pyxdg
sudo pip3 install tomli-w
cd /path/to/linxdock
sudo pip3 install .
```

## pyproject.toml

Current `pyproject.toml` dependency configuration:

```toml
[project]
requires-python = ">=3.11"
dependencies = [
    "PyQt6>=6.4.0",
    "pyxdg>=0.28",
    "python-xlib>=0.33",
    "tomli-w>=1.0.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=7.0",
    "pytest-qt>=4.2",
    "pytest-cov>=4.0",
    "ruff",
    "black",
]
```

---

*For the full `pyproject.toml` including build system, tool configuration, and project metadata, see `pyproject.toml` at the repository root.*
