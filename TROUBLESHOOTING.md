# LinxDock Troubleshooting Guide

## Issue: `make run` shows no panel

### Root Cause

The most likely cause is **no graphical display environment** available. LinxDock is a GUI application that requires either:
- X11 display server (with `$DISPLAY` environment variable set)
- Wayland compositor (with `$WAYLAND_DISPLAY` environment variable set)

### How to Check

Run these commands to check your environment:

```bash
echo "DISPLAY=$DISPLAY"
echo "WAYLAND_DISPLAY=$WAYLAND_DISPLAY"
```

If both are empty, you don't have a graphical environment available.

### Solutions

#### 1. If running locally without a desktop environment
You need to start a display server:
- Install and start X11: `startx`
- Or use Xvfb for headless testing: `Xvfb :99 & export DISPLAY=:99`

#### 2. If running via SSH
Enable X11 forwarding:
```bash
ssh -X username@hostname
# Or with more options:
ssh -Y username@hostname
```

Make sure X11 forwarding is enabled in `/etc/ssh/sshd_config`:
```
X11Forwarding yes
```

#### 3. If running in a container/VM
Pass through the display:
```bash
docker run -e DISPLAY=$DISPLAY -v /tmp/.X11-unix:/tmp/.X11-unix mycontainer
```

### Fixes Applied

The following improvements have been made to help diagnose and fix display issues:

1. **Display Environment Check** (`src/linxdock/main.py`):
   - Added early check for DISPLAY/WAYLAND_DISPLAY
   - Provides clear error message if no display is available
   - Prevents silent failures

2. **Window Visibility Improvements** (`src/linxdock/dock_window.py`):
   - Added `X11BypassWindowManagerHint` for better dock behavior
   - Added `WA_ShowWithoutActivating` attribute
   - Added minimum size constraints
   - Improved logging of window geometry and visibility state
   - Fixed auto-hide to not start hidden immediately

3. **Widget Sizing** (`src/linxdock/dock_bar.py`):
   - Added minimum size constraints to DockBar
   - Ensured trash icon always displays even with no pinned apps
   - Better logging of dock bar state

### Testing

To test if the display environment is working:

```bash
# Simple test
python3 test_simple_window.py

# Minimal dock test  
python3 minimal_test.py

# Full dock with debug output
python3 debug_run.py
```

### Common Issues

1. **Window appears but is invisible**
   - Check compositor settings for transparency support
   - Try disabling auto-hide in config: `auto_hide = false`
   - Increase opacity: `transparency = 1.0` (fully opaque)

2. **Window positioned off-screen**
   - Check multi-monitor setup
   - Verify screen geometry in logs
   - Try different position: `position = "bottom"` (or "left"/"right")

3. **No icons showing**
   - Check that pinned .desktop files exist
   - Install some default applications
   - The trash icon should always be visible

### Configuration

Edit `~/.config/linxdock/config.toml`:

```toml
position = "bottom"      # "bottom", "left", or "right"
icon_size = 48          # Size in pixels
auto_hide = false        # Disable if window disappears
transparency = 0.95      # Increase if too transparent (max 1.0)
zoom_enabled = true      # Icon zoom on hover
show_labels = false      # Show app names

# Pinned applications
pinned_apps = [
    "/usr/share/applications/firefox.desktop",
    "/usr/share/applications/org.kde.konsole.desktop",
]
```

### Still Not Working?

1. Check the logs when running:
```bash
python -m src.linxdock.main
```

2. Look for errors related to:
   - Display connection
   - Window manager compatibility  
   - Missing dependencies

3. Try running a simple Qt application to verify PyQt6 works:
```bash
python3 -c "from PyQt6.QtWidgets import QApplication, QLabel; import sys; app = QApplication(sys.argv); label = QLabel('Test'); label.show(); print('Window shown'); app.exec()"
```

4. Check compositor/window manager logs for rejection of dock windows

### Dependencies

Ensure all dependencies are installed:
```bash
pip install PyQt6 PyQt6-Qt6
```

For D-Bus support:
```bash
pip install dbus-python PyGObject
```
