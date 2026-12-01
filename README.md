# linxdock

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

## Quick Start

```bash
# Run the dock
make run

# Or directly
python -m src.linxdock.main
```

## Troubleshooting

If `make run` shows no panel, see [TROUBLESHOOTING.md](TROUBLESHOOTING.md) for solutions.

Common issues:
- **No display environment** - Requires X11 or Wayland
- **SSH without X forwarding** - Use `ssh -X`
- **Window not visible** - Check compositor transparency support

## Requirements

- Python 3.11+
- PyQt6
- X11 or Wayland display server
- Optional: dbus-python, PyGObject for D-Bus integration

## Configuration

Configuration file: `~/.config/linxdock/config.toml`

See [doc/PREFERENCES_SPEC.md](doc/PREFERENCES_SPEC.md) for all options.