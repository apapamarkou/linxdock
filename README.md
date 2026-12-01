# linxdock

A macOS-style dock panel for Linux.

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