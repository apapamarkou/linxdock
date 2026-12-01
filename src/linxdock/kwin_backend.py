"""KWin scripting backend for running-window tracking on KDE Plasma 6 Wayland."""

import json
import logging
import os
import tempfile

from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot
from PyQt6.QtDBus import (
    QDBusConnection,
    QDBusInterface,
    QDBusMessage,
)

logger = logging.getLogger(__name__)

_SERVICE = "com.example.linxdock.kwin"  # dedicated name: the main 'com.example.linxdock'
# name is (re)taken by dbus_service.py (dbus-python), which would steal KWin's
# callDBus deliveries away from this object and break window tracking.
_PATH = "/kwin"
_IFACE = "com.example.linxdock.KWin"

_KWIN_SERVICE = "org.kde.KWin"
_KWIN_SCRIPTING_PATH = "/Scripting"
_KWIN_SCRIPTING_IFACE = "org.kde.kwin.Scripting"

_MONITOR_PLUGIN = "linxdock_monitor"
_ACTIVATE_PLUGIN = "linxdock_activate"

# KWin Plasma 6 monitor script — reports all normal windows via D-Bus on any change.
_MONITOR_SCRIPT = """\
function snapshot() {
  var out = [];
  var wins = workspace.windowList();
  for (var i = 0; i < wins.length; i++) {
    var w = wins[i];
    if (!w.normalWindow || w.skipTaskbar) continue;
    out.push({
      id: String(w.internalId),
      cls: w.resourceClass,
      name: w.resourceName,
      desktop: w.desktopFileName,
      caption: w.caption,
      minimized: w.minimized,
      active: w === workspace.activeWindow
    });
  }
  callDBus(
    "com.example.linxdock.kwin", "/kwin",
    "com.example.linxdock.KWin", "WindowsChanged",
    JSON.stringify(out)
  );
}
snapshot();
workspace.windowAdded.connect(snapshot);
workspace.windowRemoved.connect(snapshot);
workspace.windowActivated.connect(snapshot);
"""

# Window-control script templates — {id} replaced with a JSON string literal.
_ACTIVATE_TMPL = """\
(function() {{
  var wins = workspace.windowList();
  for (var i = 0; i < wins.length; i++) {{
    var w = wins[i];
    if (String(w.internalId) === {id}) {{
      if (w.minimized) w.minimized = false;
      workspace.activeWindow = w;
      break;
    }}
  }}
}})();
"""

_MINIMIZE_TMPL = """\
(function() {{
  var wins = workspace.windowList();
  for (var i = 0; i < wins.length; i++) {{
    var w = wins[i];
    if (String(w.internalId) === {id}) {{
      w.minimized = true;
      break;
    }}
  }}
}})();
"""

_CLOSE_TMPL = """\
(function() {{
  var wins = workspace.windowList();
  for (var i = 0; i < wins.length; i++) {{
    var w = wins[i];
    if (String(w.internalId) === {id}) {{
      w.closeWindow();
      break;
    }}
  }}
}})();
"""



class _KWinDBusObject(QObject):
    """D-Bus adaptor object exposed at _PATH / _IFACE."""

    windows_changed = pyqtSignal(str)  # raw JSON string

    @pyqtSlot(str)
    def WindowsChanged(self, json_str: str):
        try:
            self.windows_changed.emit(json_str)
        except Exception as e:
            logger.error(f"WindowsChanged slot error: {e}")


class KWinBackend(QObject):
    """Tracks running windows on KDE Plasma 6 Wayland via KWin scripting.

    Emits windows_changed(dict) where dict maps desktop_path -> [window_id_str].
    """

    windows_changed = pyqtSignal(dict)

    def __init__(self, desktop_index, parent=None):
        super().__init__(parent)
        self._index = desktop_index
        self._bus = QDBusConnection.sessionBus()
        self._dbus_obj = _KWinDBusObject()
        self._dbus_obj.windows_changed.connect(self._on_raw)
        self._monitor_tmp: str | None = None
        self._registered = False
        self._active_window: str | None = None

    # ------------------------------------------------------------------ #
    #  Public API
    # ------------------------------------------------------------------ #

    def start(self):
        """Register D-Bus object and load the KWin monitor script."""
        try:
            self._register_service()
            self._load_monitor()
        except Exception as e:
            logger.warning(f"KWinBackend.start failed: {e}")

    def stop(self):
        """Unload KWin scripts and unregister D-Bus object."""
        try:
            self._unload_script(_MONITOR_PLUGIN)
        except Exception as e:
            logger.debug(f"stop unload monitor: {e}")
        try:
            self._unload_script(_ACTIVATE_PLUGIN)
        except Exception as e:
            logger.debug(f"stop unload activate: {e}")
        if self._registered:
            self._bus.unregisterObject(_PATH)
            self._bus.unregisterService(_SERVICE)
            self._registered = False
        if self._monitor_tmp and os.path.exists(self._monitor_tmp):
            try:
                os.unlink(self._monitor_tmp)
            except OSError:
                pass

    def activate(self, window_id) -> bool:
        """Raise and un-minimise window_id (KWin internalId string)."""
        return self._run_window_script(_ACTIVATE_TMPL, window_id)

    def minimize(self, window_id) -> bool:
        """Minimize window_id (KWin internalId string)."""
        return self._run_window_script(_MINIMIZE_TMPL, window_id)

    def close(self, window_id) -> bool:
        """Close window_id (KWin internalId string)."""
        return self._run_window_script(_CLOSE_TMPL, window_id)

    def get_active_window(self):
        """Return the internalId of the active window, or None."""
        return self._active_window

    def _run_window_script(self, template: str, window_id) -> bool:
        """Load, run and unload a one-shot window-control script."""
        try:
            script = template.format(id=json.dumps(str(window_id)))
            tmp = self._write_tmp(script, suffix="_winctl.js")
            # Unload any previous one-shot first; the freshly loaded script
            # must stay loaded until KWin has actually executed it.
            self._unload_script(_ACTIVATE_PLUGIN)
            script_id = self._load_script(tmp, _ACTIVATE_PLUGIN)
            if script_id < 0:
                return False
            self._run_script(script_id)
            # Clean up the temp file only; the script itself is unloaded on
            # the next invocation (unloading immediately can race the run()).
            try:
                os.unlink(tmp)
            except OSError:
                pass
            return True
        except Exception as e:
            logger.error(f"KWinBackend window control for {window_id}: {e}")
            return False

    # ------------------------------------------------------------------ #
    #  D-Bus registration
    # ------------------------------------------------------------------ #

    def _register_service(self):
        # Request the service name (may already be owned by dbus_service.py via dbus-python)
        if not self._bus.isConnected():
            raise RuntimeError("Session bus not connected")

        # Register our object — if the service name is already owned (by dbus_service.py)
        # we just register the new path; otherwise request the name.
        if not self._bus.registerService(_SERVICE):
            logger.debug(f"Service {_SERVICE!r} already registered (shared with dbus_service)")

        ok = self._bus.registerObject(
            _PATH,
            _IFACE,
            self._dbus_obj,
            QDBusConnection.RegisterOption.ExportAllSlots,
        )
        if not ok:
            raise RuntimeError(f"Failed to register D-Bus object at {_PATH}")
        self._registered = True
        logger.info(f"KWinBackend: registered D-Bus object {_SERVICE}{_PATH}")

    # ------------------------------------------------------------------ #
    #  KWin scripting helpers
    # ------------------------------------------------------------------ #

    def _scripting_iface(self) -> QDBusInterface:
        return QDBusInterface(
            _KWIN_SERVICE, _KWIN_SCRIPTING_PATH, _KWIN_SCRIPTING_IFACE, self._bus
        )

    def _load_script(self, path: str, plugin: str) -> int:
        """Call KWin loadScript; return script id or -1 on failure."""
        iface = self._scripting_iface()
        reply = iface.call("loadScript", path, plugin)
        if reply.type() == QDBusMessage.MessageType.ErrorMessage:
            logger.warning(f"loadScript({plugin}): {reply.errorMessage()}")
            return -1
        args = reply.arguments()
        script_id = int(args[0]) if args else -1
        logger.debug(f"loadScript({plugin}) -> id={script_id}")
        return script_id

    def _run_script(self, script_id: int):
        """Call run() on /Scripting/Script<id> or /<id> (probe both)."""
        for path in (f"/Scripting/Script{script_id}", f"/{script_id}"):
            iface = QDBusInterface(
                _KWIN_SERVICE, path, "org.kde.kwin.Script", self._bus
            )
            reply = iface.call("run")
            if reply.type() != QDBusMessage.MessageType.ErrorMessage:
                logger.debug(f"run() succeeded on path {path}")
                return
            logger.debug(f"run() on {path}: {reply.errorMessage()}")
        logger.warning(f"run() failed on both script paths for id={script_id}")

    def _unload_script(self, plugin: str):
        iface = self._scripting_iface()
        reply = iface.call("unloadScript", plugin)
        if reply.type() == QDBusMessage.MessageType.ErrorMessage:
            logger.debug(f"unloadScript({plugin}): {reply.errorMessage()}")

    def _write_tmp(self, content: str, suffix: str = ".js") -> str:
        runtime_dir = os.environ.get("XDG_RUNTIME_DIR", tempfile.gettempdir())
        fd, path = tempfile.mkstemp(suffix=suffix, dir=runtime_dir)
        with os.fdopen(fd, "w") as f:
            f.write(content)
        return path

    def _load_monitor(self):
        self._monitor_tmp = self._write_tmp(_MONITOR_SCRIPT, suffix="_monitor.js")
        # Unload stale instance first (ignore errors)
        self._unload_script(_MONITOR_PLUGIN)
        script_id = self._load_script(self._monitor_tmp, _MONITOR_PLUGIN)
        if script_id < 0:
            logger.warning("KWinBackend: failed to load monitor script — running-app tracking disabled")
            return
        self._run_script(script_id)
        logger.info("KWinBackend: monitor script loaded and running")

    # ------------------------------------------------------------------ #
    #  Window list processing
    # ------------------------------------------------------------------ #

    @pyqtSlot(str)
    def _on_raw(self, json_str: str):
        try:
            windows = json.loads(json_str)
            apps: dict[str, list[str]] = {}
            active = None
            for w in windows:
                desktop_path = self._index.match(
                    w.get("desktop", ""),
                    w.get("cls", ""),
                    w.get("name", ""),
                )
                if not desktop_path:
                    continue
                apps.setdefault(desktop_path, []).append(str(w["id"]))
                if w.get("active"):
                    active = str(w["id"])
            self._active_window = active
            self.windows_changed.emit(apps)
            logger.info(
                f"KWinBackend: {len(windows)} windows tracked, "
                f"{len(apps)} matched to desktop entries"
            )
        except Exception as e:
            logger.error(f"KWinBackend._on_raw: {e}")
