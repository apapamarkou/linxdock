# linxdock D-Bus API Reference

> See also: [Architecture — dbus_adapter.py](ARCHITECTURE.md#dbus_adapterpy) · [Architecture — kwin_backend.py](ARCHITECTURE.md#kwin_backendpy) · [Desktop Actions](DESKTOP_ACTIONS.md)

This document describes the complete D-Bus interface for linxdock, including methods, signals, implementation examples, and testing commands.

## Overview

linxdock exposes a D-Bus service for inter-process communication, allowing other applications (like linxpad) and scripts to interact with the dock programmatically.

**Service Name:** `io.github.linxdock`  
**Object Path:** `/io/github/linxdock`  
**Interface:** `io.github.linxdock.Dock1`  
**Bus:** Session bus

## Interface Definition (XML)

Complete D-Bus introspection XML:

```xml
<!DOCTYPE node PUBLIC "-//freedesktop//DTD D-BUS Object Introspection 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/introspect.dtd">
<node>
  <interface name="io.github.linxdock.Dock1">
    
    <!-- Methods -->
    <method name="PinApp">
      <arg name="desktop_path" type="s" direction="in"/>
      <arg name="response" type="s" direction="out"/>
    </method>
    
    <method name="UnpinApp">
      <arg name="desktop_path" type="s" direction="in"/>
      <arg name="response" type="s" direction="out"/>
    </method>
    
    <method name="GetPinnedApps">
      <arg name="apps" type="as" direction="out"/>
    </method>
    
    <method name="SetBadge">
      <arg name="desktop_path" type="s" direction="in"/>
      <arg name="count" type="i" direction="in"/>
    </method>
    
    <method name="SetProgress">
      <arg name="desktop_path" type="s" direction="in"/>
      <arg name="progress" type="d" direction="in"/>
    </method>
    
    <method name="BounceApp">
      <arg name="desktop_path" type="s" direction="in"/>
    </method>
    
    <method name="UpdateRunningApps">
      <arg name="apps" type="a{sai}" direction="in"/>
    </method>
    
    <method name="Quit">
      <arg name="token" type="s" direction="in"/>
      <arg name="response" type="s" direction="out"/>
    </method>
    
    <!-- Signals -->
    <signal name="AppPinned">
      <arg name="desktop_path" type="s"/>
    </signal>
    
    <signal name="AppUnpinned">
      <arg name="desktop_path" type="s"/>
    </signal>
    
    <signal name="DockReady"/>
    
  </interface>
</node>
```

## Methods

### PinApp

Pin an application to the dock.

**Signature:** `s → s` (string → string)

**Parameters:**
- `desktop_path` (string): Absolute path to .desktop file (e.g., `/usr/share/applications/firefox.desktop`)

**Returns:**
- `response` (string): `"ok"` on success, `"error: <reason>"` on invalid input or failure

**Behavior:**
1. Validates that .desktop file exists and has a `.desktop` extension
2. Parses .desktop file to extract metadata
3. Adds to pinned section of dock
4. Saves to config.toml
5. Emits `AppPinned` signal

**Errors:**
- Returns `"error: ..."` if file doesn't exist
- Returns `"error: ..."` if path is invalid (directory, wrong extension, too long)
- Duplicate pins are silently accepted (no error)

**Example:**
```python
import dbus

bus = dbus.SessionBus()
dock = bus.get_object('io.github.linxdock', '/io/github/linxdock')
iface = dbus.Interface(dock, 'io.github.linxdock.Dock1')

success = iface.PinApp('/usr/share/applications/firefox.desktop')
print(f"Pinned: {success}")  # "ok" or "error: ..."
```

---

### UnpinApp

Unpin an application from the dock.

**Signature:** `s → s` (string → string)

**Parameters:**
- `desktop_path` (string): Absolute path to .desktop file

**Returns:**
- `response` (string): `"ok"` on success, `"error: <reason>"` on invalid input or failure

**Behavior:**
1. Removes from pinned section
2. If app is running, moves to running section
3. If app is not running, removes from dock entirely
4. Saves to config.toml
5. Emits `AppUnpinned` signal

**Example:**
```python
success = iface.UnpinApp('/usr/share/applications/firefox.desktop')
print(f"Unpinned: {success}")
```

---

### GetPinnedApps

Retrieve list of all pinned applications.

**Signature:** `→ as` (void → array of strings)

**Returns:**
- `apps` (array of strings): List of absolute .desktop file paths in display order

**Example:**
```python
pinned_apps = iface.GetPinnedApps()
for app in pinned_apps:
    print(app)
```

**Output:**
```
/usr/share/applications/firefox.desktop
/usr/share/applications/org.gnome.Nautilus.desktop
/usr/share/applications/org.gnome.Terminal.desktop
```

---

### SetBadge

Set notification badge count on an app icon.

**Signature:** `si → ()` (string, int → void)

**Parameters:**
- `desktop_path` (string): Absolute path to .desktop file
- `count` (int): Badge count (0 to hide badge, 1-999 to display)

**Behavior:**
1. Finds app icon by desktop_path
2. Updates badge label text
3. Shows/hides badge based on count
4. Badge appears as red circle with white text in top-right corner

**Example:**
```python
# Show badge with count 5
iface.SetBadge('/usr/share/applications/thunderbird.desktop', 5)

# Hide badge
iface.SetBadge('/usr/share/applications/thunderbird.desktop', 0)
```

**Visual:**
```
  ⭕ 5
  🦊
Firefox
```

---

### SetProgress

Set progress bar on an app icon.

**Signature:** `sd → ()` (string, double → void)

**Parameters:**
- `desktop_path` (string): Absolute path to .desktop file
- `progress` (double): Progress value
  - `0.0` to `1.0`: Show progress bar (0% to 100%)
  - `-1.0`: Hide progress bar

**Behavior:**
1. Finds app icon by desktop_path
2. Updates progress bar rendering
3. Progress bar appears as thin colored bar at bottom of icon

**Example:**
```python
# Show 50% progress
iface.SetProgress('/usr/share/applications/transmission.desktop', 0.5)

# Show 100% progress
iface.SetProgress('/usr/share/applications/transmission.desktop', 1.0)

# Hide progress bar
iface.SetProgress('/usr/share/applications/transmission.desktop', -1.0)
```

**Visual:**
```
  🌐
  Transmission
  [████████████            ] 50%
```

---

### BounceApp

Trigger bounce animation on an app icon.

**Signature:** `s → ()` (string → void)

**Parameters:**
- `desktop_path` (string): Absolute path to .desktop file

**Behavior:**
1. Finds app icon by desktop_path
2. Starts 3-bounce animation (decreasing amplitude)
3. Animation duration: 650ms total
4. Used to draw user's attention (e.g., notification received)

**Example:**
```python
iface.BounceApp('/usr/share/applications/slack.desktop')
```

---

### UpdateRunningApps

Update the list of running applications (typically called by TaskManager).

**Signature:** `a{sai} → ()` (dict<string, array<int>> → void)

**Parameters:**
- `apps` (dict): Mapping of desktop_path → list of window IDs
  - Key (string): Absolute .desktop file path
  - Value (array of ints): X11 window IDs (XIDs)

**Behavior:**
1. Updates running indicators on pinned icons
2. Adds/removes icons in running section
3. Updates window ID mappings for each app

**Example:**
```python
running_apps = {
    '/usr/share/applications/firefox.desktop': [12345678, 12345679],
    '/usr/share/applications/code.desktop': [87654321]
}
iface.UpdateRunningApps(running_apps)
```

**Note:** This method is typically called by linxdock's internal TaskManager, not by external applications.

---

### Quit

Exit linxdock gracefully.

**Signature:** `s → s` (string → string)

**Parameters:**
- `token` (string): Authentication token. Pass an empty string `""` for unauthenticated calls; a non-empty token is validated against the caller's UID.

**Returns:**
- `response` (string): `"ok"` on success, `"error: <reason>"` if the caller is not authorised

**Behavior:**
1. Saves current configuration
2. Closes all windows
3. Exits QApplication event loop

**Example:**
```python
iface.Quit()
```

## Signals

### AppPinned

Emitted when an application is pinned to the dock.

**Signature:** `s` (string)

**Parameters:**
- `desktop_path` (string): Absolute path to pinned .desktop file

**Example (listening):**
```python
import dbus
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

DBusGMainLoop(set_as_default=True)

bus = dbus.SessionBus()

def app_pinned_handler(desktop_path):
    print(f"App pinned: {desktop_path}")

bus.add_signal_receiver(
    app_pinned_handler,
    signal_name='AppPinned',
    dbus_interface='io.github.linxdock.Dock1',
    bus_name='io.github.linxdock',
    path='/io/github/linxdock'
)

loop = GLib.MainLoop()
loop.run()
```

---

### AppUnpinned

Emitted when an application is unpinned from the dock.

**Signature:** `s` (string)

**Parameters:**
- `desktop_path` (string): Absolute path to unpinned .desktop file

---

### DockReady

Emitted when linxdock has finished initialization and is ready to accept D-Bus calls.

**Signature:** `()` (void)

**Use Case:** External applications can wait for this signal before making API calls to ensure linxdock is fully initialized.

**Example:**
```python
def dock_ready_handler():
    print("linxdock is ready!")
    # Now safe to make D-Bus calls

bus.add_signal_receiver(
    dock_ready_handler,
    signal_name='DockReady',
    dbus_interface='io.github.linxdock.Dock1',
    bus_name='io.github.linxdock',
    path='/io/github/linxdock'
)
```

## PyQt6 Implementation (Server Side)

Complete implementation using PyQt6's QtDBus module:

```python
# dbus_adapter.py (QtDBus)

from PyQt6.QtDBus import QDBusConnection, QDBusAbstractAdaptor, QDBusMessage
from PyQt6.QtCore import pyqtSlot, pyqtSignal, QObject
import logging

class DockDBusAdapter(QDBusAbstractAdaptor):
    """D-Bus adaptor for linxdock Dock interface."""
    
    # D-Bus interface name
    Q_CLASSINFO("D-Bus Interface", "io.github.linxdock.Dock1")
    
    # Signals
    AppPinned = pyqtSignal(str)
    AppUnpinned = pyqtSignal(str)
    DockReady = pyqtSignal()
    
    def __init__(self, dock_window):
        super().__init__(dock_window)
        self.dock_window = dock_window
    
    @pyqtSlot(str, result=str)
    def PinApp(self, desktop_path: str) -> str:
        """Pin application to dock."""
        logging.info(f"D-Bus: PinApp({desktop_path})")
        success = self.dock_window.dock_bar.pin_app(desktop_path)
        if success:
            self.AppPinned.emit(desktop_path)
        return "ok" if success else "error: pin failed"
    
    @pyqtSlot(str, result=str)
    def UnpinApp(self, desktop_path: str) -> str:
        """Unpin application from dock."""
        logging.info(f"D-Bus: UnpinApp({desktop_path})")
        success = self.dock_window.dock_bar.unpin_app(desktop_path)
        if success:
            self.AppUnpinned.emit(desktop_path)
        return "ok" if success else "error: not pinned"
    
    @pyqtSlot(result='as')
    def GetPinnedApps(self) -> list[str]:
        """Return list of pinned desktop paths."""
        return self.dock_window.config.pinned_apps
    
    @pyqtSlot(str, int)
    def SetBadge(self, desktop_path: str, count: int):
        """Set badge count on icon."""
        logging.debug(f"D-Bus: SetBadge({desktop_path}, {count})")
        icon = self.dock_window.dock_bar.find_icon(desktop_path)
        if icon:
            icon.set_badge_count(count)
        else:
            logging.warning(f"Icon not found: {desktop_path}")
    
    @pyqtSlot(str, float)
    def SetProgress(self, desktop_path: str, progress: float):
        """Set progress bar on icon (0.0-1.0, -1 to hide)."""
        logging.debug(f"D-Bus: SetProgress({desktop_path}, {progress})")
        icon = self.dock_window.dock_bar.find_icon(desktop_path)
        if icon:
            icon.set_progress(progress)
        else:
            logging.warning(f"Icon not found: {desktop_path}")
    
    @pyqtSlot(str)
    def BounceApp(self, desktop_path: str):
        """Trigger bounce animation on icon."""
        logging.debug(f"D-Bus: BounceApp({desktop_path})")
        icon = self.dock_window.dock_bar.find_icon(desktop_path)
        if icon:
            icon.start_bounce()
        else:
            logging.warning(f"Icon not found: {desktop_path}")
    
    @pyqtSlot('a{sai}')
    def UpdateRunningApps(self, apps: dict[str, list[int]]):
        """Update running apps (desktop_path -> window IDs)."""
        self.dock_window.dock_bar.update_running_apps(apps)
    
    @pyqtSlot(str, result=str)
    def Quit(self, token: str) -> str:
        """Exit linxdock. Pass empty string for unauthenticated call."""
        logging.info("D-Bus: Quit() called")
        self.dock_window.close()
        return "ok"


def register_dbus_service(dock_window) -> bool:
    """Register D-Bus service for linxdock.
    
    Args:
        dock_window: DockWindow instance
    
    Returns:
        True if registration successful, False otherwise
    """
    bus = QDBusConnection.sessionBus()
    
    if not bus.isConnected():
        logging.error("Cannot connect to D-Bus session bus")
        return False
    
    # Register service name
    if not bus.registerService("io.github.linxdock"):
        error = bus.lastError()
        logging.error(f"Cannot register D-Bus service: {error.name()}: {error.message()}")
        return False
    
    # Create and register adaptor
    adaptor = DockDBusAdaptor(dock_window)
    
    # Register object path
    if not bus.registerObject("/io/github/linxdock", dock_window):
        error = bus.lastError()
        logging.error(f"Cannot register D-Bus object: {error.name()}: {error.message()}")
        return False
    
    logging.info("D-Bus service registered successfully: io.github.linxdock")
    
    # Emit ready signal
    adaptor.DockReady.emit()
    
    return True
```

## dbus-python Implementation (Client Side)

> **Note:** The `dbus-python` package is no longer a linxdock dependency. The examples below use `dbus-python` as a convenience for external clients that already have it. The linxdock server side uses `PyQt6.QtDBus` exclusively. You can also use `gdbus` from the command line (see section below).

For applications that need to call linxdock from Python:

```python
#!/usr/bin/env python3
"""Example client for linxdock D-Bus API."""

import dbus
import dbus.mainloop.glib
from gi.repository import GLib

def main():
    # Set up D-Bus main loop
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    
    # Connect to session bus
    bus = dbus.SessionBus()
    
    try:
        # Get linxdock proxy object
        dock_obj = bus.get_object('io.github.linxdock', 
                                   '/io/github/linxdock')
        dock = dbus.Interface(dock_obj, 'io.github.linxdock.Dock1')
        
        # Pin an app
        response = dock.PinApp('/usr/share/applications/firefox.desktop')
        print(f"Pin Firefox: {response}")  # "ok" or "error: ..."
        
        # Get pinned apps
        pinned = dock.GetPinnedApps()
        print(f"Pinned apps: {pinned}")
        
        # Set badge
        dock.SetBadge('/usr/share/applications/firefox.desktop', 3)
        print("Badge set to 3")
        
        # Set progress
        dock.SetProgress('/usr/share/applications/firefox.desktop', 0.75)
        print("Progress set to 75%")
        
        # Bounce
        dock.BounceApp('/usr/share/applications/firefox.desktop')
        print("Bounce animation triggered")
        
    except dbus.DBusException as e:
        print(f"D-Bus error: {e}")

if __name__ == '__main__':
    main()
```

## linxpad → linxdock Drag-Pin Protocol

Step-by-step protocol for drag-and-drop pinning from linxpad:

### linxpad (Drag Source)

```python
# In linxpad/src/linxpad/app_icon.py

from PyQt6.QtCore import Qt, QMimeData
from PyQt6.QtGui import QDrag

class AppIcon(QWidget):
    def mouseMoveEvent(self, event):
        if not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        
        # Start drag
        drag = QDrag(self)
        mime_data = QMimeData()
        
        # Set custom MIME type with .desktop path
        mime_data.setData("application/x-linxpad-desktop-path", 
                         self.desktop_path.encode('utf-8'))
        
        # Set text fallback
        mime_data.setText(self.desktop_path)
        
        # Set drag pixmap (icon image)
        drag.setPixmap(self.icon_label.pixmap())
        drag.setHotSpot(self.icon_label.rect().center())
        
        drag.setMimeData(mime_data)
        
        # Execute drag
        result = drag.exec(Qt.DropAction.CopyAction)
```

### linxdock (Drop Target)

```python
# In linxdock/src/linxdock/dock_bar.py

from PyQt6.QtCore import Qt

class DockBar(QWidget):
    def __init__(self, parent, config):
        super().__init__(parent)
        self.setAcceptDrops(True)
        # ...
    
    def dragEnterEvent(self, event):
        # Accept drops from linxpad
        if event.mimeData().hasFormat("application/x-linxpad-desktop-path"):
            event.acceptProposedAction()
        elif event.mimeData().hasText():
            # Fallback to text
            text = event.mimeData().text()
            if text.endswith('.desktop'):
                event.acceptProposedAction()
    
    def dragMoveEvent(self, event):
        # Show insertion indicator
        self.update_drop_indicator(event.position().toPoint())
        event.acceptProposedAction()
    
    def dropEvent(self, event):
        # Extract .desktop path
        if event.mimeData().hasFormat("application/x-linxpad-desktop-path"):
            data = event.mimeData().data("application/x-linxpad-desktop-path")
            desktop_path = data.data().decode('utf-8')
        else:
            desktop_path = event.mimeData().text()
        
        # Pin the app
        success = self.pin_app(desktop_path)
        
        if success:
            event.acceptProposedAction()
        else:
            event.ignore()
        
        self.clear_drop_indicator()
```

## gdbus Command-Line Testing

Test D-Bus API from the terminal using `gdbus`:

### Call Methods

```bash
# Pin an app
gdbus call --session \
  --dest io.github.linxdock \
  --object-path /io/github/linxdock \
  --method io.github.linxdock.Dock1.PinApp \
  '/usr/share/applications/firefox.desktop'
# Output: ('ok',)

# Unpin an app
gdbus call --session \
  --dest io.github.linxdock \
  --object-path /io/github/linxdock \
  --method io.github.linxdock.Dock1.UnpinApp \
  '/usr/share/applications/firefox.desktop'
# Output: ('ok',)

# Get pinned apps
gdbus call --session \
  --dest io.github.linxdock \
  --object-path /io/github/linxdock \
  --method io.github.linxdock.Dock1.GetPinnedApps
# Output: (['/usr/share/applications/firefox.desktop', '/usr/share/applications/code.desktop'],)

# Set badge
gdbus call --session \
  --dest io.github.linxdock \
  --object-path /io/github/linxdock \
  --method io.github.linxdock.Dock1.SetBadge \
  '/usr/share/applications/thunderbird.desktop' 5
# Output: ()

# Set progress
gdbus call --session \
  --dest io.github.linxdock \
  --object-path /io/github/linxdock \
  --method io.github.linxdock.Dock1.SetProgress \
  '/usr/share/applications/transmission.desktop' 0.75
# Output: ()

# Bounce app
gdbus call --session \
  --dest io.github.linxdock \
  --object-path /io/github/linxdock \
  --method io.github.linxdock.Dock1.BounceApp \
  '/usr/share/applications/slack.desktop'
# Output: ()

# Quit linxdock
gdbus call --session \
  --dest io.github.linxdock \
  --object-path /io/github/linxdock \
  --method io.github.linxdock.Dock1.Quit \
  ''
# Output: ('ok',)
```

### Monitor Signals

```bash
# Monitor all signals from linxdock
gdbus monitor --session \
  --dest io.github.linxdock

# Output (when app is pinned):
# /io/github/linxdock: io.github.linxdock.Dock1.AppPinned ('/usr/share/applications/firefox.desktop',)

# Output (when dock is ready):
# /io/github/linxdock: io.github.linxdock.Dock1.DockReady ()
```

### Introspect Interface

```bash
# Get interface XML
gdbus introspect --session \
  --dest io.github.linxdock \
  --object-path /io/github/linxdock

# Output: (shows complete XML definition)
```

## Unity LauncherEntry Compatibility

linxdock can listen for Unity LauncherEntry signals to receive badge and progress updates from applications that use the Unity API (e.g., Firefox, Thunderbird, Steam).

### Unity LauncherEntry Protocol

**D-Bus Interface:** `com.canonical.Unity.LauncherEntry`  
**Object Path:** `/com/canonical/Unity/LauncherEntry/<desktop_id>`  
**Signal:** `Update`

**Signal Parameters:**
- `app_uri` (string): `application://<desktop_filename>`
- `properties` (dict): `{"count": 5, "count-visible": true, "progress": 0.75, "progress-visible": true}`

### linxdock Implementation

```python
# In dbus_adapter.py (QtDBus)

def setup_unity_launcher_listener(dock_bar):
    """Listen for Unity LauncherEntry Update signals."""
    bus = QDBusConnection.sessionBus()
    
    # Connect to Unity LauncherEntry signal
    bus.connect(
        "",  # Service name (empty = all)
        "",  # Path (empty = all)
        "com.canonical.Unity.LauncherEntry",  # Interface
        "Update",  # Signal name
        dock_bar,  # Receiver object
        "handleUnityUpdate(QString,QVariantMap)"  # Slot signature
    )
    
    logging.info("Listening for Unity LauncherEntry signals")

# In DockBar class:
@pyqtSlot(str, 'QVariantMap')
def handleUnityUpdate(self, app_uri: str, properties: dict):
    """Handle Unity LauncherEntry Update signal."""
    # Extract desktop filename from app_uri
    # app_uri format: "application://firefox.desktop"
    if not app_uri.startswith("application://"):
        return
    
    desktop_filename = app_uri.replace("application://", "")
    desktop_path = f"/usr/share/applications/{desktop_filename}"
    
    # Find icon
    icon = self.find_icon(desktop_path)
    if not icon:
        return
    
    # Update badge
    if properties.get("count-visible", False):
        count = properties.get("count", 0)
        icon.set_badge_count(count)
    else:
        icon.set_badge_count(0)
    
    # Update progress
    if properties.get("progress-visible", False):
        progress = properties.get("progress", 0.0)
        icon.set_progress(progress)
    else:
        icon.set_progress(-1.0)
```

### Testing Unity LauncherEntry

```bash
# Simulate Unity LauncherEntry signal
gdbus emit --session \
  --object-path /com/canonical/Unity/LauncherEntry/firefox \
  --signal com.canonical.Unity.LauncherEntry.Update \
  'application://firefox.desktop' \
  "{'count': <int64 5>, 'count-visible': <true>, 'progress': <0.5>, 'progress-visible': <true>}"
```

## Error Handling

### Client-Side Errors

```python
import dbus

try:
    bus = dbus.SessionBus()
    dock = bus.get_object('io.github.linxdock', '/io/github/linxdock')
    iface = dbus.Interface(dock, 'io.github.linxdock.Dock1')
    
    response = iface.PinApp('/invalid/path.desktop')
    if response.startswith("error:"):
        print(f"Failed to pin app: {response}")

except dbus.exceptions.DBusException as e:
    if e.get_dbus_name() == 'org.freedesktop.DBus.Error.ServiceUnknown':
        print("linxdock is not running")
    elif e.get_dbus_name() == 'org.freedesktop.DBus.Error.NoReply':
        print("linxdock did not respond (timeout)")
    else:
        print(f"D-Bus error: {e}")
```

### Server-Side Errors

linxdock handles errors gracefully:
- Invalid .desktop paths → returns `"error: ..."`, logs warning
- Non-existent icons → logs warning, continues
- D-Bus registration failure → non-fatal, dock continues without IPC

## Security Considerations

1. **Session Bus Only:** linxdock uses the session bus, not system bus (no elevated privileges)
2. **Path Validation:** All .desktop paths are validated before use
3. **No Shell Execution:** Exec commands are parsed safely (no shell=True in subprocess)
4. **Rate Limiting:** Future versions may add rate limiting for SetBadge/SetProgress to prevent abuse

---

This D-Bus API provides complete programmatic control over linxdock for integration with linxpad and other desktop applications.
