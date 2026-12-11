# linxdock

[![CI](https://github.com/apapamarkou/linxdock/actions/workflows/ci.yml/badge.svg)](https://github.com/apapamarkou/linxdock/actions/workflows/ci.yml)

A macOS-style dock panel for Linux.

## Features

- **Application Launcher** - Pin favorite apps and launch them with a click
- **Window Management** - Shows running apps with dot indicators
- **Desktop Actions** - Quick access to app actions (New Window, Private Mode, etc.) via context menus
- **Window Previews** - Hover over icons to see window thumbnails
- **Multi-Window Support** - Right-click to select specific windows when an app has multiple
- **Zoom Animation** - Icons smoothly zoom on hover (configurable)
- **Auto-hide** - Optionally hide the dock when not in use
- **Wayland & X11** - Native support for both display servers
- **Themeable** - Respects system icon themes

## Installation

### From a distro package (recommended)

Pre-built packages are available for most distributions. Download from the [releases page](https://github.com/apapamarkou/linxdock/releases) and install with your package manager:

| Format | Install command |
|--------|----------------|
| Debian / Ubuntu (`.deb`) | `sudo apt install ./linxdock_*.deb` |
| Fedora (`.rpm`) | `sudo dnf install ./linxdock-*.rpm` |
| openSUSE (`.rpm`) | `sudo zypper install ./linxdock-*.rpm` |
| Arch Linux | `makepkg -si` (use the `PKGBUILD` from `packaging/specs/`) |
| AppImage | `chmod +x linxdock-*.AppImage && ./linxdock-*.AppImage` |

### User-local install from source

```bash
git clone https://github.com/apapamarkou/linxdock.git
cd linxdock
make install      # installs into ~/.local/
```

This copies the Python package, registers the `linxdock` and `linxdock-preferences` console scripts, installs the SVG icons, and registers both `.desktop` files so the apps appear in your launcher. Run `make uninstall` to reverse it, or `make wipe` to also remove configuration and state files.

### Run from source (no install)

```bash
make run
```

## Packaging

Build all supported package formats at once:

```bash
make packages
```

Build a single format interactively:

```bash
make package
```

Or specify the format directly:

```bash
bash packaging/scripts/packages.sh --format deb      # Debian/Ubuntu .deb
bash packaging/scripts/packages.sh --format rpm      # Fedora .rpm
bash packaging/scripts/packages.sh --format opensuse # openSUSE .rpm
bash packaging/scripts/packages.sh --format arch     # Arch PKGBUILD
bash packaging/scripts/packages.sh --format appimage # AppImage
bash packaging/scripts/packages.sh --format tarball  # source tarball
```

Built packages land in `packaging/output/`. Run `make test-packages` (or `make test-package` for one format) to validate them. See [`packaging/scripts/`](packaging/scripts/) for the individual build scripts and [`packaging/specs/`](packaging/specs/) for the format-specific spec files.

### linxdock-preferences

`linxdock-preferences` is a standalone preferences app that ships alongside the dock. It is installed and packaged automatically with linxdock. Changes apply immediately — there is no OK/Apply/Cancel; the dock picks them up via file-watcher without restarting. You can launch it from your application menu or from the dock's right-click menu.

---

Repository: <https://github.com/apapamarkou/linxdock>
Issue tracker: <https://github.com/apapamarkou/linxdock/issues>

## Documentation

- [Architecture overview](doc/ARCHITECTURE.md) — module map, component hierarchy, threading model
- [Preferences reference](doc/PREFERENCES_SPEC.md) — all configuration keys, defaults, and validation rules
- [D-Bus API](doc/DBUS_API.md) — programmatic control via D-Bus (badges, pinning, progress)
- [Desktop Actions](doc/DESKTOP_ACTIONS.md) — right-click quicklist support
- [Dependencies](doc/DEPENDENCIES.md) — runtime and development dependencies
- [Changelog](CHANGELOG.md) — release history

## Troubleshooting

If `make run` shows no panel, see [TROUBLESHOOTING.md](TROUBLESHOOTING.md) for solutions.

Common issues:
- **No display environment** - Requires X11 or Wayland
- **SSH without X forwarding** - Use `ssh -X`
- **Window not visible** - Check compositor transparency support

## Requirements

- Python 3.11+
- PyQt6 (includes QtDBus for D-Bus IPC)
- X11 or Wayland display server

## Configuration

Configuration file: `~/.config/linxdock/config.toml`

Example configuration:

```toml
# Dock position: "bottom", "left", or "right"
position = "bottom"

# Icon size in pixels (32–128)
icon_size = 48

# Automatically hide the dock when not in use
auto_hide = false
auto_hide_delay_ms = 300

# Transparency: 0.0 (invisible) to 1.0 (fully opaque)
transparency = 0.85

# Hover-zoom effect
zoom_enabled = true
zoom_factor = 1.5   # 1.25–1.75
zoom_range = 3      # number of icons affected (1–5)

# Click a running app's icon to minimize its window
click_to_minimize = true

# Show app name labels below icons
show_labels = false
label_font_size = 11

[appearance]
# Background color — must be a 6-digit hex value (#rrggbb)
background_color = "#1e1e2e"
border_radius = 16
padding = 8
icon_spacing = 6
```

> **Note:** Colors support `#rrggbb` hex format, `#rrggbbaa` (alpha stripped), `rgb(r,g,b)`, and `rgba(r,g,b,a)` (converted to `#rrggbb`). Anything else falls back to the default value.

### Environment variables

| Variable | Value | Effect |
|----------|-------|--------|
| `LINXDOCK_KB` | `none` | Disables keyboard focus for the dock (prevents the dock from stealing focus from raised windows). Omit this variable to allow on-demand keyboard interactivity. |

See [doc/PREFERENCES_SPEC.md](doc/PREFERENCES_SPEC.md) for the full list of options and validation rules.