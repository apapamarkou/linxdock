# LinxDock Troubleshooting Guide

## Window Selection from Context Menu

### Issue
When right-clicking an app with multiple windows, the context menu shows "Window 1", "Window 2", etc. Clicking these menu items should raise and focus the selected window, but on some systems (particularly Wayland) the window may not come forward.

### Root Cause
The overlay popup menu (layer-shell surface) may interfere with window activation if the activation happens before the popup closes. The popup is on top of all windows and may prevent the activated window from coming to the foreground.

### Solution (Implemented)
Window activation is now deferred by 50ms using `QTimer.singleShot()`. This ensures:
1. User clicks menu item
2. Popup closes immediately
3. 50ms delay passes
4. Window activation happens (popup is now gone)
5. Window successfully comes to foreground

This fix applies to both:
- Wayland overlay menu (layer-shell surface)
- X11 native QMenu

### Testing
To test this fix:
1. Launch an app with multiple windows (e.g., Firefox with multiple windows)
2. Right-click the app icon in the dock
3. Select one of the "Window N" items
4. The selected window should now properly come to the foreground

---

## ⚠️ CRITICAL ISSUE: Clicking running app icons doesn't activate windows (UNSOLVED)

### Symptoms
- ✓ Clicking a non-running app icon launches the app correctly
- ✗ Clicking a running app icon (with dot indicator) does **nothing**
- ✗ The window doesn't come to the front or activate
- ✓ Right-click context menus work fine
- ✓ Hover previews work
- ✓ App launching works

### Root Cause
**KDE Plasma 6 Wayland activation policy blocks window activation from dock scripts.**

The technical chain works perfectly:
1. ✓ Click events ARE detected
2. ✓ Activation method IS called  
3. ✓ KWin script loads successfully
4. ✓ KWin script runs (returns True)
5. **✗ `workspace.activeWindow = w` does NOTHING**

### Evidence

Logs show the entire chain executing:
```
2026-12-01 19:51:11,751 - KWinBackend.activate called with window_id={fd0cfe2d...}
2026-12-01 19:51:11,755 - KWinBackend.activate: _run_window_script returned True  
2026-12-01 19:51:11,755 - activate_window: backend.activate returned True
```

**But the window does not activate.**

### The Terminal Test Proves It's Not the Script

The **SAME** KWin activation script works when run from terminal:

```bash
# Create test script
cat > /tmp/activate.js << 'EOF'
var wins = workspace.windowList();
for (var i = 0; i < wins.length; i++) {
  var w = wins[i];
  if (w.resourceClass === "firefox") {
    if (w.minimized) w.minimized = false;
    workspace.activeWindow = w;
    break;
  }
}
EOF

# Load and run from terminal - THIS WORKS!
SCRIPT_ID=$(qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting.loadScript /tmp/activate.js test_activate)
qdbus6 org.kde.KWin /$SCRIPT_ID org.kde.kwin.Script.run
# Firefox activates successfully ✓
```

When the **dock runs the identical script via QDBusInterface**, nothing happens ✗

### Why This Happens

**Wayland activation tokens.** On Wayland, activating a window requires an activation token from a real user input event. Terminal commands inherit activation context. D-Bus calls from background applications (like docks) do not.

KWin's scripting API (`workspace.activeWindow = w`) does not provide a way to pass activation tokens, so scripts cannot perform "trusted" activations.

### Attempted Fixes (All Failed)

We tried everything:

1. ✗ KeyboardInteractivity changes (None → OnDemand)
2. ✗ Moving click handling to parent widget
3. ✗ Fixing input region mask  
4. ✗ workspace.raiseWindow() before activeWindow
5. ✗ w.demandsAttention manipulation
6. ✗ Releasing dock keyboard focus  
7. ✗ 50ms-500ms delays before activation
8. ✗ Moving window to current desktop first
9. ✗ Subprocess calls to qdbus6
10. ✗ Passing event timestamps
11. ✗ Hiding dock window temporarily
12. ✗ Setting w.active = true directly
13. ✗ Multiple KWin script approaches

**None work. The issue is in KWin/Wayland, not the dock code.**

### Workarounds for Users

Since we cannot fix this at the application level:

#### Option 1: Use KDE's Window Switcher
- `Alt+Tab` - Cycle through windows
- `Meta+W` - Overview effect (shows all windows)
- `Meta+Tab` - Present Windows effect

#### Option 2: Use X11 Instead of Wayland  
The dock works **perfectly** on X11:
1. Log out of Plasma
2. At login screen, select "Plasma (X11)" session  
3. Log in - dock will work correctly

#### Option 3: Use a Different Dock
Docks that work on Plasma 6 Wayland likely use:
- Native Plasma widgets (latte-dock uses Plasma's own activation)
- Or they have C++ code using xdg_activation_v1 protocol directly

#### Option 4: Wait for KWin Fix
This may be a KWin bug where D-Bus script callers should inherit activation rights.

### For Developers

Possible solutions that require deeper work:

1. **Implement xdg_activation_v1 protocol in C++**
   - Requires ctypes bindings to libwayland-client
   - Get activation token from mouse event serial
   - Pass token to compositor for window activation
   - Complex but "proper" Wayland way

2. **Use org.kde.PlasmaWindowManagement D-Bus interface**
   - Check if KWin exposes window objects with requestActivate() method
   - May have same activation token issues

3. **Report to KDE**
   - This may be a KWin limitation/bug
   - Scripts loaded via D-Bus should inherit caller's activation rights
   - File bug at bugs.kde.org

4. **Rewrite as Plasma Widget**
   - Plasma's own widgets can activate windows
   - Would require complete rewrite in QML/C++

### Status

**UNSOLVED and likely UNSOLVABLE** at the Python/scripting level.

This is a fundamental Wayland security/policy issue. The dock cannot provide activation tokens that KWin requires. Users must either:
- Use X11 session instead of Wayland
- Use Alt+Tab for window switching  
- Wait for KWin to provide better D-Bus activation APIs

---

## Issue: `make run` shows no panel

### Root Cause

No graphical display environment available. LinxDock requires:
- X11 display server (`$DISPLAY` set), or
- Wayland compositor (`$WAYLAND_DISPLAY` set)

### Check Your Environment

```bash
echo "DISPLAY=$DISPLAY"
echo "WAYLAND_DISPLAY=$WAYLAND_DISPLAY"
```

If both empty → no graphical environment.

### Solutions

#### Running Locally
Start a display server:
```bash
startx  # Full X11
# or
Xvfb :99 & export DISPLAY=:99  # Headless testing
```

#### Via SSH  
Enable X11 forwarding:
```bash
ssh -X username@hostname
```

Ensure `/etc/ssh/sshd_config` has:
```
X11Forwarding yes
```

#### In Container/VM
Pass through the display:
```bash
docker run -e DISPLAY=$DISPLAY -v /tmp/.X11-unix:/tmp/.X11-unix mycontainer
```

### Configuration

Edit `~/.config/linxdock/config.toml`:

```toml
position = "bottom"      # "bottom", "left", or "right"
icon_size = 48          # Size in pixels
auto_hide = false       # Disable if window disappears
transparency = 0.95     # 0.0 (invisible) to 1.0 (opaque)
zoom_enabled = true     # Icon zoom on hover
show_labels = false     # Show app names

pinned_apps = [
    "/usr/share/applications/firefox.desktop",
    "/usr/share/applications/org.kde.konsole.desktop",
]
```

### Dependencies

```bash
pip install PyQt6 PyQt6-Qt6 dbus-python PyGObject
```



## Desktop Entry Actions Not Showing in Context Menus

### Issue
Application context menu actions (like "New Window", "New Private Window" for Firefox) were not appearing in app icon context menus even when defined in the application's `.desktop` file.

### Root Cause
The desktop entry parser was incorrectly accessing action groups. It was using:
```python
entry.get(f"Desktop Action {action_name}", "Exec")
```

This syntax is invalid for the pyxdg library. The correct way to access keys in a specific group is to use the `group` parameter:
```python
entry.get("Exec", group=f"Desktop Action {action_name}")
```

### Solution (Fixed)
The parser in `src/linxdock/desktop_entry.py` has been corrected to:
```python
# Get the action name and exec from the Desktop Action group
action_display_name = entry.get("Name", group=f"Desktop Action {action_name}")
action_exec = entry.get("Exec", group=f"Desktop Action {action_name}")
if action_exec:
    # Use the display name if available, otherwise use the action key
    display_name = action_display_name or action_name
    actions[display_name] = action_exec
```

This properly accesses action groups as defined in the [freedesktop.org Desktop Entry Specification](https://specifications.freedesktop.org/desktop-entry/1.1/extra-actions.html).

### Desktop File Format
Actions are defined in desktop files following this structure:

```ini
[Desktop Entry]
Name=My Application
Exec=myapp
Actions=NewWindow;NewPrivateWindow;

[Desktop Action NewWindow]
Name=New Window
Exec=myapp --new-window

[Desktop Action NewPrivateWindow]
Name=New Private Window
Exec=myapp --private-window
```

### How It Works Now
1. The dock parses the `Actions` key to get action identifiers
2. For each action, it reads the `[Desktop Action <name>]` group
3. It extracts the `Name` (display label) and `Exec` (command) from each group
4. These actions appear in the app icon's context menu
5. Clicking an action launches the specified command

### Examples
Common applications with desktop actions:
- **Firefox**: New Window, New Private Window
- **Chrome**: New Window, New Incognito Window  
- **Terminal**: New Window, New Tab
- **File Manager**: New Window, Open as Administrator

All these actions should now appear correctly in the context menu when right-clicking the app icon.
