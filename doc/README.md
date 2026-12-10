# linxdock

> A macOS-style dock panel for Linux, built with PyQt6

[![License: GPL-3.0-or-later](https://img.shields.io/badge/License-GPL%203.0%20or%20later-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Python: 3.11+](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![PyQt6: 6.4+](https://img.shields.io/badge/PyQt6-6.4+-green.svg)](https://www.riverbankcomputing.com/software/pyqt/)

linxdock is a beautiful, customizable dock panel for Linux that brings the elegant macOS dock experience to your desktop. Built with PyQt6, it provides smooth animations, intelligent window management, and deep desktop integration.

## ✨ Features

### Core Features
1. **Pinned App Icons** — Persistent favorite apps saved to TOML configuration
2. **Running App Indicators** — Visual dot indicator below active application icons
3. **Trash Icon** — System trash access, always positioned at the far right
4. **Drag-to-Reorder** — Smooth reordering with QPropertyAnimation visual feedback
5. **Context Menus** — Right-click menus on icons (with .desktop actions) and empty areas

### Appearance & Behavior
6. **Preferences Dialog** — Customize icon size, transparency, position, zoom, auto-hide, and more
7. **Icon Zoom Effect** — macOS-style magnification with gaussian curve on hover
8. **Intelligent Auto-Hide** — Dock slides away when not needed, appears on edge hover
9. **Transparency Control** — Adjustable dock background transparency (0-100%)
10. **Multi-Position Support** — Bottom, left, or right screen edge placement

### Advanced Features
11. **Folder Support** — Group multiple apps in expandable folder popups
12. **Badge Notifications** — Numeric badges on icons (e.g., unread message count)
13. **Progress Indicators** — Thin progress bars for long-running operations
14. **Bounce Animations** — Attention-grabbing bounce on launch or notifications
15. **Window Preview** — Hover to see live window thumbnails (X11)
16. **Drag Files to Icons** — Drop files onto app icons to open them
17. **Minimize-to-Icon** — Smooth animation when minimizing windows
18. **Multi-Monitor Support** — Per-monitor or shared dock configurations
19. **Workspace Awareness** — Show only apps from current virtual desktop
20. **App Grouping & Separators** — Visual organization with draggable separators

### Integration
- **D-Bus API** — Full IPC support for scripting and integration
- **linxpad Communication** — Drag apps from linxpad launchpad to pin them
- **Unity LauncherEntry** — Automatic badge/progress from compatible apps
- **X11 & Wayland** — Support for both display servers

## 🔧 Technology Stack

| Component | Technology | Version |
|-----------|-----------|---------|
| Language | Python | 3.11+ |
| GUI Framework | PyQt6 | 6.4+ |
| Build System | hatchling | latest |
| Configuration | TOML | stdlib/tomli |
| IPC | QtDBus + dbus-python | 1.3+ |
| Window Management | python-xlib (X11) | 0.33+ |
| Desktop Integration | pyxdg | 0.28+ |
| File Watching | watchdog | 3.0+ |
| Testing | pytest + pytest-qt | 7.0+ |
| Linting | ruff + black | latest |

## 📦 Installation

### Development Installation

```bash
# Clone the repository
cd /home/user/Projects/linxdock

# Install in development mode
pip install -e ".[dev]"
```

### System Dependencies

**Arch Linux:**
```bash
sudo pacman -S python python-pyqt6 python-dbus python-xlib python-pyxdg python-watchdog
```

**Debian/Ubuntu:**
```bash
sudo apt install python3 python3-pyqt6 python3-dbus python3-xlib python3-xdg python3-watchdog
```

**Fedora:**
```bash
sudo dnf install python3 python3-qt6 python3-dbus python3-xlib python3-pyxdg python3-watchdog
```

## 🚀 Quick Start

After installation, run:

```bash
linxdock
```

The dock will appear at the bottom of your screen with default settings.

### First-Time Configuration

1. Right-click on an empty area of the dock
2. Select **Preferences**
3. Customize appearance, behavior, and position
4. Changes apply immediately (most settings) or after restart (advanced settings)

### Pinning Applications

**Method 1: Drag from linxpad**
- Launch linxpad
- Drag any app icon to the dock
- The app is automatically pinned

**Method 2: Right-click running app**
- Launch any application
- Find its icon in the dock's running section
- Right-click and select **Pin to Dock**

**Method 3: D-Bus command**
```bash
gdbus call --session --dest com.example.linxdock \
  --object-path /com/example/linxdock/Dock1 \
  --method com.example.linxdock.Dock1.PinApp \
  '/usr/share/applications/firefox.desktop'
```

## ⚙️ Configuration

Configuration is stored in `~/.config/linxdock/config.toml`

### Example Configuration

```toml
[dock]
position = "bottom"          # bottom | left | right
icon_size = 48               # 32-128
auto_hide = false
auto_hide_delay_ms = 300
transparency = 0.85          # 0.0-1.0
zoom_enabled = true
zoom_factor = 1.5            # 1.0-2.5
zoom_range = 3               # icons affected by zoom
show_labels = false
label_font_size = 11

[dock.appearance]
background_color = "#1e1e2e"
border_radius = 16
padding = 8
icon_spacing = 6

[pinned]
apps = [
    "/usr/share/applications/firefox.desktop",
    "/usr/share/applications/org.gnome.Nautilus.desktop",
    "/usr/share/applications/org.gnome.Terminal.desktop"
]

[pinned.folders]
"Development" = [
    "/usr/share/applications/code.desktop",
    "/usr/share/applications/github-desktop.desktop"
]

[behavior]
click_to_minimize = true
right_click_raises = false
bounce_on_launch = true
bounce_on_notify = true
```

### Live Reload

Most configuration changes apply immediately. The dock watches `config.toml` for changes and reloads automatically.

## 🔌 D-Bus API

linxdock exposes a D-Bus interface for scripting and integration.

| Method | Signature | Description |
|--------|-----------|-------------|
| `PinApp` | `s → s` | Pin application by .desktop path; returns "ok" or "error: ..." |
| `UnpinApp` | `s → s` | Unpin application by .desktop path; returns "ok" or "error: ..." |
| `GetPinnedApps` | `→ as` | Get list of pinned .desktop paths |
| `SetBadge` | `si → s` | Set numeric badge on icon (0-999); returns "ok" or "error: ..." |
| `SetProgress` | `sd → s` | Set progress bar (0.0-1.0 or -1); returns "ok" or "error: ..." |
| `BounceApp` | `s → s` | Trigger bounce animation; returns "ok" or "error: ..." |
| `UpdateRunningApps` | `a{si} → ()` | Update running window list |
| `Quit` | `→ ()` | Exit linxdock |

**D-Bus Service:** `com.example.linxdock`  
**Object Path:** `/com/example/linxdock/Dock1`  
**Interface:** `com.example.linxdock.Dock1`

### Example: Set Badge Count

```bash
gdbus call --session --dest com.example.linxdock \
  --object-path /com/example/linxdock/Dock1 \
  --method com.example.linxdock.Dock1.SetBadge \
  '/usr/share/applications/thunderbird.desktop' 5
```

See [DBUS_API.md](DBUS_API.md) for complete API documentation.

## 🎨 Customization

### Icon Themes

linxdock respects your system icon theme. It uses `QIcon.fromTheme()` with intelligent fallbacks:
1. System icon theme (from XDG settings)
2. Hicolor theme
3. Icon path specified in .desktop file
4. Generic application icon

### Appearance Presets

Create custom presets by saving different `config.toml` files:

```bash
# Save current config as preset
cp ~/.config/linxdock/config.toml ~/.config/linxdock/presets/minimal.toml

# Load preset
cp ~/.config/linxdock/presets/minimal.toml ~/.config/linxdock/config.toml
```

## 🧪 Testing

Run the test suite:

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=linxdock --cov-report=html

# Run specific test file
pytest tests/test_config.py -v
```

## 🐛 Troubleshooting

### Dock doesn't appear
1. Check if D-Bus session bus is running: `echo $DBUS_SESSION_BUS_ADDRESS`
2. Verify PyQt6 installation: `python -c "from PyQt6.QtWidgets import QApplication"`
3. Check logs: `journalctl --user -u linxdock -f` (if running as systemd service)

### Icons not loading
1. Verify icon theme is installed: `ls /usr/share/icons/`
2. Check .desktop file paths: `ls /usr/share/applications/`
3. Test icon resolution: `python -c "from PyQt6.QtGui import QIcon; print(QIcon.fromTheme('firefox').isNull())"`

### Drag from linxpad not working
1. Ensure both linxpad and linxdock are running
2. Check D-Bus service is registered: `gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus --method org.freedesktop.DBus.ListNames | grep linxdock`
3. Verify MIME type support in drag data

### High CPU usage
1. Disable zoom effect in Preferences → Behavior
2. Increase auto-hide delay to reduce redraws
3. Disable window previews in Preferences → Advanced

## 📚 Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — System architecture and component design
- [SPEC.md](SPEC.md) — Detailed functional specification
- [DBUS_API.md](DBUS_API.md) — D-Bus API reference
- [UI_UX_DESIGN.md](UI_UX_DESIGN.md) — UI/UX design and mockups
- [PREFERENCES_SPEC.md](PREFERENCES_SPEC.md) — Configuration specification
- [DEPENDENCIES.md](DEPENDENCIES.md) — Dependency information
- [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) — Phase-by-phase implementation guide

## 🤝 Related Projects

- **linxpad** — macOS-style application launchpad for Linux ([GitHub placeholder])
  - Built with the same PyQt6 stack
  - Communicates with linxdock via D-Bus
  - Drag-and-drop app pinning support

## 📄 License

linxdock is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version.

This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.

You should have received a copy of the GNU General Public License along with this program. If not, see <https://www.gnu.org/licenses/>.

## 🙏 Acknowledgments

Inspired by:
- macOS Dock — Apple Inc.
- Plank — Elementary OS dock
- Cairo-Dock — Feature-rich Linux dock
- latte-dock — KDE Plasma dock

Built with love for the Linux desktop community.
