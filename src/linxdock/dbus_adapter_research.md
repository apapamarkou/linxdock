# QtDBus / QDBusAbstractAdaptor Research Notes

**Purpose:** Guide migration from `dbus-python` + GLib polling (10 ms timer, ~1 % idle CPU)
to `PyQt6.QtDBus`, which integrates natively with the Qt event loop — no polling required.

---

## 1. Environment Confirmed

| Item | Value |
|------|-------|
| PyQt6 | 6.11.0 |
| Qt | 6.11.2 |
| `PyQt6.QtDBus` module | available at `/usr/lib64/python3.14/site-packages/PyQt6/QtDBus.abi3.so` |
| Session bus reachable | yes (`QDBusConnection.sessionBus().isConnected() == True`) |

All classes needed are present: `QDBusAbstractAdaptor`, `QDBusConnection`,
`QDBusInterface`, `QDBusMessage`, `QDBusObjectPath`, etc.

---

## 2. Creating a QDBusAbstractAdaptor Subclass

```python
from PyQt6 import QtDBus
from PyQt6.QtCore import QObject, pyqtClassInfo, pyqtSignal, pyqtSlot

IFACE = "com.example.linxdock.Dock1"

@pyqtClassInfo("D-Bus Interface", IFACE)   # <-- sets the interface name in introspection XML
class DockAdaptor(QtDBus.QDBusAbstractAdaptor):
    # D-Bus signals are plain pyqtSignal on the adaptor class
    AppPinned  = pyqtSignal(str)
    AppUnpinned = pyqtSignal(str)
    DockReady  = pyqtSignal()

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        # False = do not auto-relay Qt signals from parent; we drive emissions manually
        self.setAutoRelaySignals(False)

    # --- D-Bus methods ---

    @pyqtSlot(str, result=bool)          # 'result=' sets the out_signature
    def PinApp(self, desktop_path: str) -> bool:
        ...

    @pyqtSlot(result="QStringList")      # returns array-of-strings
    def GetPinnedApps(self):
        ...

    @pyqtSlot(str, int)                  # no result= → void return
    def SetBadge(self, desktop_path: str, count: int) -> None:
        ...

    @pyqtSlot(str, float)
    def SetProgress(self, desktop_path: str, progress: float) -> None:
        ...
```

**Key rule:** the adaptor *must* be constructed with the target `QObject` as its `parent`.
QtDBus ties the adaptor's lifetime to the parent; the parent is what you pass to
`registerObject`.

---

## 3. Registering Methods as D-Bus Slots

Use `@pyqtSlot(...)` with the exact Python types that map to D-Bus signatures:

| Python type | D-Bus wire type |
|-------------|-----------------|
| `str`       | `s`             |
| `int`       | `i` (or `u`, `x` depending on context — Qt picks `i`) |
| `float`     | `d`             |
| `bool`      | `b`             |
| `list[str]` / `result="QStringList"` | `as` |
| `None` / no `result=` | `` (void) |

The `@pyqtSlot` decorator is **required**; undecorated Python methods are invisible
to the QtDBus introspection/dispatch machinery.

---

## 4. Registering the Service on the Session Bus

```python
from PyQt6 import QtDBus
from PyQt6.QtCore import QObject

# 1. Create the parent QObject (the "real" object the adaptor hangs off)
parent = QObject()

# 2. Create the adaptor — attaches itself to parent automatically
adaptor = DockAdaptor(parent)

# 3. Get the session bus connection
conn = QtDBus.QDBusConnection.sessionBus()

# 4. Claim the well-known name
ok = conn.registerService("com.example.linxdock")
# Returns True even if the name is already owned (Qt queues the request).
# Check conn.lastError() on failure.

# 5. Register the object under a path, exporting adaptors
ok = conn.registerObject(
    "/com/example/linxdock/Dock",
    parent,
    QtDBus.QDBusConnection.RegisterOption.ExportAdaptors,
)
```

`ExportAdaptors` tells QtDBus to publish every `QDBusAbstractAdaptor` attached to
`parent`.  Other `RegisterOption` flags (`ExportAllSlots`, `ExportAllSignals`, etc.)
skip the adaptor pattern; **do not use them** — they expose everything on `parent`
itself, including Qt-internal slots.

---

## 5. Emitting D-Bus Signals

After registration, emit D-Bus signals like any Qt signal:

```python
adaptor.AppPinned.emit("/path/to/app.desktop")
adaptor.DockReady.emit()
```

QtDBus intercepts the emission and broadcasts it on the bus automatically.

---

## 6. No GLib / No Polling Timer Required

`dbus-python` requires a GLib main loop and a 10 ms `QTimer` to pump it
(`GLib.MainContext.default().iteration(False)`).  `QDBusConnection.sessionBus()`
integrates directly with Qt's event loop — **no timer needed**.

Both `QCoreApplication` and `QApplication` work; linxdock uses `QApplication`,
which is confirmed compatible.

---

## 7. PyQt6-Specific Gotchas

### 7.1 `Q_CLASSINFO` → `@pyqtClassInfo`
In C++ you write `Q_CLASSINFO("D-Bus Interface", "com.example...")`.
In PyQt6 there is no `Q_CLASSINFO` function; use the `@pyqtClassInfo` class
decorator from `PyQt6.QtCore` instead.  Without it, QtDBus assigns a generated
interface name (usually the adaptor class name), and introspection XML will be wrong.

### 7.2 Adaptor GC Safety
Deleting the Python reference to the adaptor does **not** destroy it, because QtDBus
transfers ownership to the parent `QObject`.  The adaptor lives as long as `parent`
lives.  However, keeping a Python reference (`self._adaptor = adaptor`) is good
practice so you can call `emit` on it from application code.

### 7.3 `result=` for Non-Void Returns
`@pyqtSlot(str, result=bool)` — the `result` keyword is mandatory for any method
that returns a value.  Omitting it makes the slot void in D-Bus introspection and
the return value is silently dropped.

### 7.4 `registerService` Return Value
`registerService` returns `True` even when the name is already owned (Qt queues a
replacement request).  It returns `False` only on a hard bus error.  To detect
"name already taken" check `conn.lastError()` after the call.

### 7.5 Thread Safety
`QDBusConnection::sessionBus()` dispatches incoming method calls on the Qt event
loop thread, so adaptor slot bodies run on the main thread — **no separate
`DBusSignalEmitter`/`QObject` bridge is needed**.  The existing `DBusSignalEmitter`
pattern in `dbus_service.py` exists solely to marshal dbus-python's thread-pool
callbacks onto the Qt thread; QtDBus eliminates the need for it.

### 7.6 `setAutoRelaySignals(False)`
Leave this `False` unless the parent QObject has signals with names that exactly
match the D-Bus signal names and you want auto-forwarding.  Explicit `emit` calls
on the adaptor signals are cleaner and less surprising.

---

## 8. Migration Sketch

```
Current (dbus-python):               Target (QtDBus):
─────────────────────                ──────────────────
dbus.mainloop.glib.DBusGMainLoop()   (removed)
GLib QTimer (10 ms)                  (removed)
DBusSignalEmitter (thread bridge)    (removed — not needed)
dbus.service.BusName(...)            conn.registerService(BUS_NAME)
dbus.service.Object subclass         QDBusAbstractAdaptor subclass
  @dbus.service.method(...)            @pyqtSlot(..., result=...)
  @dbus.service.signal(...)            pyqtSignal(...)
  dbus.Array([...], signature="s")     plain Python list[str]
```

The `DockBar` and `DockWindow` integration points (`.pin_app`, `.unpin_app`, etc.)
remain unchanged; only the service layer is replaced.

---

## 9. Minimal Working Skeleton

```python
from PyQt6 import QtDBus
from PyQt6.QtCore import QObject, pyqtClassInfo, pyqtSignal, pyqtSlot

BUS_NAME     = "com.example.linxdock"
OBJECT_PATH  = "/com/example/linxdock/Dock"
IFACE        = "com.example.linxdock.Dock1"


@pyqtClassInfo("D-Bus Interface", IFACE)
class DockAdaptor(QtDBus.QDBusAbstractAdaptor):
    AppPinned   = pyqtSignal(str)
    AppUnpinned = pyqtSignal(str)
    DockReady   = pyqtSignal()

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self.setAutoRelaySignals(False)

    @pyqtSlot(str, result=bool)
    def PinApp(self, desktop_path: str) -> bool: ...

    @pyqtSlot(str, result=bool)
    def UnpinApp(self, desktop_path: str) -> bool: ...

    @pyqtSlot(result="QStringList")
    def GetPinnedApps(self): ...

    @pyqtSlot(str, int)
    def SetBadge(self, desktop_path: str, count: int) -> None: ...

    @pyqtSlot(str, float)
    def SetProgress(self, desktop_path: str, progress: float) -> None: ...

    @pyqtSlot(str)
    def BounceApp(self, desktop_path: str) -> None: ...

    @pyqtSlot()
    def Quit(self) -> None: ...


def register_dbus_service(dock_bar) -> "DockAdaptor | None":
    conn = QtDBus.QDBusConnection.sessionBus()
    if not conn.isConnected():
        return None

    parent = QObject()
    adaptor = DockAdaptor(parent)
    # wire adaptor methods → dock_bar slots here

    if not conn.registerService(BUS_NAME):
        return None
    if not conn.registerObject(
        OBJECT_PATH, parent,
        QtDBus.QDBusConnection.RegisterOption.ExportAdaptors
    ):
        return None

    return adaptor
```
