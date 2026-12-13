# linxdock

[![CI](https://github.com/apapamarkou/linxdock/actions/workflows/ci.yml/badge.svg)](https://github.com/apapamarkou/linxdock/actions/workflows/ci.yml)

A macOS-style dock panel for Linux.

| The Dock (with zoom effect) | Fan Stack folder view |
|--------|----------------|
|<img width="1920" height="1080" alt="Screenshot_20261213_201844" src="https://github.com/user-attachments/assets/4a1664e7-e902-4052-bf7e-ec71add7fef4" />|<img width="1920" height="1080" alt="Screenshot_20261213_201927" src="https://github.com/user-attachments/assets/3d342c17-2932-4204-ab2a-4bcd4878105f" />|
| List folder view | Grid folder view |
|<img width="1920" height="1080" alt="Screenshot_20261213_201949" src="https://github.com/user-attachments/assets/a45ff54f-5a62-424f-bf7e-8dc371c98df7" />|<img width="1920" height="1080" alt="Screenshot_20261213_202008" src="https://github.com/user-attachments/assets/e676b7a6-922c-4a4c-b426-a3600fec423c" />|
| Application actions | Preferences |
|<img width="1920" height="1080" alt="Screenshot_20261213_202023" src="https://github.com/user-attachments/assets/aa877d13-2936-441b-b0ba-c52d7c2d6652" />|<img width="1920" height="1080" alt="Screenshot_20261213_202042" src="https://github.com/user-attachments/assets/81efa30a-7428-422d-884c-fc9abc665ca2" />|
| Video ||
|https://github.com/user-attachments/assets/98143183-acae-4838-ac64-09a6c6788d32||

## Features

- **Application Launcher** - Pin favorite apps and launch them with a click
- **Window Management** - Shows running apps with dot indicators
- **Desktop Actions** - Quick access to app actions (New Window, Private Mode, etc.) via context menus
- **Window Previews** - Hover over icons to see window thumbnails (X11 only)
- **Multi-Window Support** - Right-click to select specific windows when an app has multiple
- **Zoom Animation** - Icons smoothly zoom on hover (configurable)
- **Auto-hide** - Optionally hide the dock when not in use
- **Wayland & X11** - Runs on both; on Wayland, running-app tracking currently works on KDE Plasma 6 only
- **Themeable** - Respects system icon themes
- **Drag to Add Apps** - Drag from launchers to add app icons
- **Drag to Add Folders** - Drag folders onto the dock to add them
- **Drop Files on Apps** - Drag a file onto an icon to launch that app with the file open
- **Drag from File Views** - Drag from file views into apps, file managers, trash or other folder views
- **Drag to Reorder** - Rearrange icons by dragging
- **Drag to Remove** - Drag icons or folders out of the dock to remove them
- **Drag to Pin/Unpin** - Pin or unpin apps by dragging
- **Trash** - Open or empty the trash right from the dock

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

## Preferences

`linxdock-preferences` is a standalone preferences app that ships alongside the dock. It is installed and packaged automatically with linxdock. Changes apply immediately — there is no OK/Apply/Cancel; the dock picks them up via file-watcher without restarting. You can launch it from your application menu or from the dock's right-click menu. Use it to change the dock's position, icon size, zoom, auto-hide and appearance.

---

Repository: <https://github.com/apapamarkou/linxdock>
Issue tracker: <https://github.com/apapamarkou/linxdock/issues>

## Documentation

- [Architecture overview](doc/ARCHITECTURE.md) — module map, component hierarchy, threading model
- [Preferences reference](doc/PREFERENCES_SPEC.md) — all settings and defaults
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
