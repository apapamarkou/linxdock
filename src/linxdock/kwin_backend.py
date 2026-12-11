"""KWin scripting backend for running-window tracking on KDE Plasma 6 Wayland."""

import json
import logging
import os
import re
import tempfile
import uuid
from pathlib import Path

from PyQt6.QtCore import QObject, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtDBus import (
    QDBusConnection,
    QDBusInterface,
    QDBusMessage,
)

logger = logging.getLogger(__name__)

_SERVICE = "io.github.linxdock.kwin"  # dedicated name: the main 'io.github.linxdock'
# name is (re)taken by dbus_adapter.py (QtDBus), which would steal KWin's
# callDBus deliveries away from this object and break window tracking.
_PATH = "/kwin"
_IFACE = "io.github.linxdock.KWin"

_KWIN_SERVICE = "org.kde.KWin"
_KWIN_SCRIPTING_PATH = "/Scripting"
_KWIN_SCRIPTING_IFACE = "org.kde.kwin.Scripting"

_MONITOR_PLUGIN = "linxdock_monitor"
_ACTIVATE_PLUGIN = "linxdock_activate"

# Metadata comment prefix embedded in every generated KWin script so
# scripts can later be attributed to (and unloaded by) the dock instance
# that loaded them. Format: "// linxdock-instance-uuid: <uuid>"
INSTANCE_UUID_MARKER = "linxdock-instance-uuid"
_UUID_COMMENT_RE = re.compile(
    rf"^\s*//\s*{INSTANCE_UUID_MARKER}\s*:\s*(\S+)\s*$", re.MULTILINE
)


def parse_script_uuid(content: str) -> str | None:
    """Extract the linxdock instance UUID from a KWin script's metadata.

    Returns the UUID from the first `// linxdock-instance-uuid: <uuid>`
    comment line, or None if the script carries no (or malformed) tag.
    """
    match = _UUID_COMMENT_RE.search(content)
    return match.group(1) if match else None


def read_script_instance_id(path: str) -> str | None:
    """Read a KWin script file and return its embedded instance UUID.

    KWin's scripting D-Bus API offers no way to read back a loaded
    script's contents, so attribution is done from the script file
    itself (KWin loads scripts from files we wrote).
    """
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            content = f.read()
    except OSError as e:
        logger.debug(f"read_script_instance_id({path}): {e}")
        return None
    return parse_script_uuid(content)


# Temp-file suffixes _write_tmp() uses for the scripts it hands to KWin.
_SCRIPT_SUFFIXES = ("_monitor.js", "_winctl.js")


def find_linxdock_script_files() -> list[tuple[str, str | None]]:
    """Scan temp dirs for linxdock KWin script files from any instance.

    KWin's scripting D-Bus API cannot enumerate loaded scripts, so the
    dock attributes scripts from the (persistent) files KWin loaded them
    from — including stale ones left by previous, killed instances.

    Returns (path, instance_uuid) pairs; uuid is None for untagged files
    (e.g. written before UUID tagging was introduced).
    """
    dirs: list[Path] = []
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        dirs.append(Path(runtime))
    dirs.append(Path(tempfile.gettempdir()))
    results: list[tuple[str, str | None]] = []
    for d in dict.fromkeys(dirs):  # dedupe, keep order
        try:
            entries = list(d.iterdir())
        except OSError:
            continue
        for p in entries:
            if not p.is_file() or not p.name.endswith(_SCRIPT_SUFFIXES):
                continue
            results.append((str(p), read_script_instance_id(str(p))))
    return results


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
    "io.github.linxdock.kwin", "/kwin",
    "io.github.linxdock.KWin", "WindowsChanged",
    JSON.stringify(out)
  );
}
snapshot();
workspace.windowAdded.connect(snapshot);
workspace.windowRemoved.connect(snapshot);
workspace.windowActivated.connect(snapshot);
"""

# Window-control script templates — {id} replaced with a JSON string literal,
# {token} with the completion token passed back via OneShotDone.
_ACTIVATE_TMPL = """\
(function() {{
  var wins = workspace.windowList();
  print("linxdock: activate script running, " + wins.length + " windows");
  for (var i = 0; i < wins.length; i++) {{
    var w = wins[i];
    if (String(w.internalId) === {id}) {{
      print("linxdock: activating " + w.caption);
      // Unminimize first
      if (w.minimized) w.minimized = false;

      // Bring it to the current desktop if it lives elsewhere. Guarded: a
      // throw here must never prevent the activation below.
      try {{
        if (!w.onAllDesktops && w.desktops.length > 0 &&
            w.desktops.indexOf(workspace.currentDesktop) === -1) {{
          w.desktops = [workspace.currentDesktop];
        }}
      }} catch(e) {{}}

      // Plasma 6: assigning activeWindow activates AND raises.
      workspace.activeWindow = w;
      print("linxdock: activeWindow now " + (workspace.activeWindow ? workspace.activeWindow.caption : "null"));

      break;
    }}
  }}
  callDBus("io.github.linxdock.kwin", "/kwin",
           "io.github.linxdock.KWin", "OneShotDone", {token});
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
  callDBus("io.github.linxdock.kwin", "/kwin",
           "io.github.linxdock.KWin", "OneShotDone", {token});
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
  callDBus("io.github.linxdock.kwin", "/kwin",
           "io.github.linxdock.KWin", "OneShotDone", {token});
}})();
"""

# Cursor-query template: reports the global pointer position (Wayland clients
# cannot read it themselves while the pointer is outside their surfaces).
_CURSOR_TMPL = """\
(function() {{
  var p = workspace.cursorPos;
  callDBus("io.github.linxdock.kwin", "/kwin",
           "io.github.linxdock.KWin", "CursorPos",
           {token} + "|" + Math.round(p.x) + "|" + Math.round(p.y));
  callDBus("io.github.linxdock.kwin", "/kwin",
           "io.github.linxdock.KWin", "OneShotDone", {token});
}})();
"""
# Raise-folder template: finds a File Manager window whose caption contains
# the folder name, unminimizes and activates it, returns "found" or "notfound".
_RAISE_FOLDER_TMPL = """\
(function() {{
  var folderName = {folder_name};
  var desktopId = {desktop_id}.toLowerCase().replace(/\\.desktop$/, "");
  var shortId = desktopId.split(".").pop();
  var wins = workspace.windowList();
  var found = false;
  for (var i = 0; i < wins.length; i++) {{
    var w = wins[i];
    var dfn = (w.desktopFileName || "").toLowerCase().replace(/\\.desktop$/, "");
    var rc = (w.resourceClass || "").toString().toLowerCase();
    var isFm = desktopId !== "" &&
      ((dfn !== "" && dfn === desktopId) || rc === desktopId || rc === shortId);
    if (isFm && w.caption && w.caption.indexOf(folderName) !== -1) {{
      print("linxdock: raise_folder found " + w.caption);
      if (w.minimized) w.minimized = false;
      try {{
        if (!w.onAllDesktops && w.desktops.length > 0 &&
            w.desktops.indexOf(workspace.currentDesktop) === -1) {{
          w.desktops = [workspace.currentDesktop];
        }}
      }} catch(e) {{}}
      workspace.activeWindow = w;
      found = true;
      break;
    }}
  }}
  callDBus("io.github.linxdock.kwin", "/kwin",
           "io.github.linxdock.KWin", "OneShotDone", found ? "found:" + {token} : "notfound:" + {token});
}})();
"""


def new_instance_uuid() -> str:
    """Generate a UUID identifying one dock process run.

    Used to distinguish KWin scripts loaded by this instance from stale
    scripts left behind by previous (e.g. Ctrl+C-killed) runs.
    """
    return uuid.uuid4().hex


def get_state_dir() -> Path:
    """Return the linxdock state directory (~/.local/state/linxdock)."""
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base) / "linxdock"


def get_instance_id_path() -> Path:
    """Return the path of the current-instance id file."""
    return get_state_dir() / "instance.id"


def save_instance_id(instance_id: str) -> bool:
    """Persist instance_id to ~/.local/state/linxdock/instance.id.

    Uses a temp file + os.replace() for an atomic-safe write. The dock
    keeps running (returns False) if the state dir is not writable.
    """
    try:
        state_dir = get_state_dir()
        state_dir.mkdir(parents=True, exist_ok=True)
        tmp = state_dir / f".instance.id.{os.getpid()}.tmp"
        tmp.write_text(instance_id + "\n", encoding="utf-8")
        os.replace(tmp, get_instance_id_path())
        return True
    except OSError as e:
        logger.warning(f"KWinBackend: cannot persist instance id: {e}")
        return False


class _KWinDBusObject(QObject):
    """D-Bus adaptor object exposed at _PATH / _IFACE."""

    windows_changed = pyqtSignal(str)  # raw JSON string
    oneshot_done = pyqtSignal(str)  # one-shot completion token
    cursor_pos = pyqtSignal(str)  # "<token>|<x>|<y>"

    @pyqtSlot(str)
    def CursorPos(self, payload: str):
        try:
            self.cursor_pos.emit(payload)
        except (RuntimeError, ValueError) as e:
            logger.error(f"CursorPos slot error: {e}")

    @pyqtSlot(str)
    def WindowsChanged(self, json_str: str):
        try:
            self.windows_changed.emit(json_str)
        except (RuntimeError, ValueError) as e:
            logger.error(f"WindowsChanged slot error: {e}")

    @pyqtSlot(str)
    def OneShotDone(self, token: str):
        try:
            self.oneshot_done.emit(token)
        except (RuntimeError, ValueError) as e:
            logger.error(f"OneShotDone slot error: {e}")


class KWinBackend(QObject):
    """Tracks running windows on KDE Plasma 6 Wayland via KWin scripting.

    Emits windows_changed(dict) where dict maps desktop_path -> [window_id_str].
    """

    windows_changed = pyqtSignal(dict)

    def __init__(self, desktop_index, parent=None, instance_id=None):
        super().__init__(parent)
        # Unique identifier for this dock instance, used to tag KWin scripts
        # so stale scripts from previous runs can be distinguished.
        self.instance_id = instance_id or new_instance_uuid()
        save_instance_id(self.instance_id)
        self._index = desktop_index
        self._bus = QDBusConnection.sessionBus()
        self._dbus_obj = _KWinDBusObject()
        self._dbus_obj.windows_changed.connect(self._on_raw)
        self._dbus_obj.oneshot_done.connect(self._on_oneshot_done)
        self._dbus_obj.cursor_pos.connect(self._on_cursor_pos)
        # gen -> callback(x, y) awaiting a cursor-position reply
        self._cursor_callbacks: dict = {}
        self._monitor_tmp: str | None = None
        # File of the most recent one-shot control script. KWin reads the
        # script file ASYNCHRONOUSLY after run(), so it must outlive run().
        self._oneshot_tmp: str | None = None
        self._oneshot_gen = 0
        # Generation of the one-shot already cleaned up (callback received
        # or safety-net fired), used to make _finish_oneshot idempotent.
        self._oneshot_done_gen = 0
        # gen -> callback run when a raise_window_for_folder script finds nothing
        self._raise_not_found: dict = {}
        self._registered = False
        self._active_window: str | None = None
        # True once WE own _SERVICE on the bus. KWin's callDBus delivers to
        # the *name owner*, so until we own it, window events are lost.
        self._service_ok = False
        self._service_retry_timer = QTimer(self)
        self._service_retry_timer.setInterval(5000)
        self._service_retry_timer.timeout.connect(self._ensure_service)
        # Map of KWin internalId -> PlasmaWindow D-Bus path for direct activation
        self._plasma_windows: dict[str, str] = {}

    # ------------------------------------------------------------------ #
    #  Public API
    # ------------------------------------------------------------------ #

    def plugin_name(self, base: str) -> str:
        """Return a KWin script (plugin) name scoped to this instance.

        Combining the shared base name with this instance's UUID lets the
        dock recognize and unload only scripts it loaded itself.
        """
        return f"{base}_{self.instance_id}"

    def _tag_script(self, content: str) -> str:
        """Prefix script content with this instance's UUID metadata comment."""
        return f"// {INSTANCE_UUID_MARKER}: {self.instance_id}\n" + content

    def start(self):
        """Register D-Bus object and load the KWin monitor script."""
        # A previous instance killed with Ctrl+C may have left one-shot
        # scripts behind. Those belong to another instance and must be
        # left alone (Task 3.1.5); only log their presence for diagnosis.
        for p, uid in find_linxdock_script_files():
            if uid is not None and uid != self.instance_id:
                logger.info(
                    f"KWinBackend: stale script {p} (owner {uid}) "
                    f"left alone — not owned by this instance"
                )
        try:
            self._register_service()
        except (RuntimeError, OSError) as e:
            logger.warning(f"KWinBackend: D-Bus registration failed: {e}")
        try:
            self._load_monitor()
        except (RuntimeError, ValueError, OSError) as e:
            logger.warning(f"KWinBackend: monitor load failed: {e}")
        # Keep trying to own the delivery name — it may be held briefly by
        # a previous dock instance at startup. Once we own it, re-arm the
        # monitor so KWin sends us a fresh window snapshot.
        if not self._service_ok:
            self._service_retry_timer.start()

    def _ensure_service(self):
        """Periodic check that we still own the delivery service name.

        `registerService` returns True both when we own the name and when we
        (re)acquire it, and False while someone else holds it. Retries until
        we own it, then re-runs the monitor so KWin sends a fresh snapshot.
        """
        got = self._bus.registerService(_SERVICE)
        if not self._service_ok:
            if got:
                self._service_ok = True
                self._service_retry_timer.stop()
                logger.info(
                    f"KWinBackend: acquired D-Bus name {_SERVICE}; re-arming monitor"
                )
                try:
                    self._load_monitor()
                except (RuntimeError, ValueError, OSError) as e:
                    logger.warning(f"KWinBackend: monitor re-arm failed: {e}")
            # else: name still held elsewhere — keep retrying
        elif not got:
            # We lost the name to another instance — flag and keep retrying
            self._service_ok = False
            logger.warning(f"KWinBackend: lost D-Bus name {_SERVICE}; retrying")

    def stop(self):
        """Stop retry timer, unload KWin scripts and unregister D-Bus object."""
        self._service_retry_timer.stop()
        try:
            self._unload_script(self.plugin_name(_MONITOR_PLUGIN), self._monitor_tmp)
        except (RuntimeError, OSError) as e:
            logger.debug(f"stop unload monitor: {e}")
        try:
            self._unload_script(self.plugin_name(_ACTIVATE_PLUGIN), self._oneshot_tmp)
        except (RuntimeError, OSError) as e:
            logger.debug(f"stop unload activate: {e}")
        if self._registered:
            self._bus.unregisterObject(_PATH)
            self._bus.unregisterService(_SERVICE)
            self._registered = False
        self._remove_file(self._monitor_tmp)
        self._remove_file(self._oneshot_tmp)

    def activate(self, window_id, timestamp=None) -> bool:
        """Raise and un-minimise window_id (KWin internalId string).

        Args:
            window_id: KWin internal window ID (UUID string with braces)
            timestamp: Optional event timestamp for activation (milliseconds since epoch)
        """
        logger.info(
            f"KWinBackend.activate called with window_id={window_id}, timestamp={timestamp}"
        )
        result = self._run_window_script(_ACTIVATE_TMPL, window_id, timestamp=timestamp)
        logger.info(f"KWinBackend.activate: _run_window_script returned {result}")
        return result

    def minimize(self, window_id) -> bool:
        """Minimize window_id (KWin internalId string)."""
        return self._run_window_script(_MINIMIZE_TMPL, window_id)

    def close(self, window_id) -> bool:
        """Close window_id (KWin internalId string)."""
        return self._run_window_script(_CLOSE_TMPL, window_id)

    def raise_window_for_folder(
        self, folder_name: str, desktop_id: str = "", on_not_found=None
    ) -> bool:
        """Find a file manager window (by desktop id / class) showing folder_name.

        Only windows whose desktopFileName equals desktop_id (ignoring
        ``.desktop``) or whose resourceClass matches, and whose caption
        contains folder_name, are raised.

        Returns True once the one-shot KWin script is dispatched. The match
        result arrives asynchronously: ``on_not_found`` is called if the script
        reports no matching window, or if it never reports back.
        """
        try:
            self._oneshot_gen += 1
            gen = self._oneshot_gen
            token = f"{self.instance_id}:{gen}"
            script = _RAISE_FOLDER_TMPL.format(
                folder_name=json.dumps(folder_name),
                desktop_id=json.dumps(desktop_id or ""),
                token=json.dumps(token),
            )
            script = self._tag_script(script)
            self._unload_script(self.plugin_name(_ACTIVATE_PLUGIN), self._oneshot_tmp)
            self._remove_file(self._oneshot_tmp)
            tmp = self._write_tmp(script, suffix="_winctl.js")
            self._oneshot_tmp = tmp
            script_id = self._load_script(tmp, self.plugin_name(_ACTIVATE_PLUGIN))
            if script_id < 0:
                return False
            if on_not_found is not None:
                self._raise_not_found[gen] = on_not_found
            self._run_script(script_id)
            QTimer.singleShot(3000, lambda: self._finish_oneshot(gen, tmp, token))
            logger.debug(
                f"raise_window_for_folder: script dispatched for {folder_name!r}"
            )
            return True
        except (RuntimeError, ValueError, OSError) as e:
            logger.error(f"KWinBackend.raise_window_for_folder: {e}")
            return False

    def get_active_window(self):
        """Return the internalId of the active window, or None."""
        return self._active_window

    def query_cursor_pos(self, callback) -> bool:
        """Ask KWin for the global cursor position; calls callback(x, y)."""
        gen = self._oneshot_gen + 1
        self._cursor_callbacks[gen] = callback
        if not self._run_window_script(_CURSOR_TMPL, ""):
            self._cursor_callbacks.pop(gen, None)
            return False
        # Drop the callback if KWin never answers.
        QTimer.singleShot(1000, lambda: self._cursor_callbacks.pop(gen, None))
        return True

    def _on_cursor_pos(self, payload: str):
        token, _, rest = payload.partition("|")
        instance, _, gen_str = token.rpartition(":")
        if instance != self.instance_id or not gen_str.isdigit():
            return
        callback = self._cursor_callbacks.pop(int(gen_str), None)
        if callback is None:
            return
        try:
            x_str, y_str = rest.split("|")
            callback(int(x_str), int(y_str))
        except ValueError:
            logger.warning(f"CursorPos: bad payload {payload!r}")

    def _run_window_script(self, template: str, window_id, timestamp=None) -> bool:
        """Load, run and clean up a one-shot window-control script.

        Cleanup is event-driven: the script reports completion via the
        OneShotDone D-Bus callback (token = "<instance-uuid>:<gen>"), which
        unloads it as soon as KWin has executed it. A bounded safety-net
        timer only covers the case where the callback never arrives
        (script error, D-Bus name not owned).
        """
        try:
            self._oneshot_gen += 1
            gen = self._oneshot_gen
            token = f"{self.instance_id}:{gen}"
            script = template.format(
                id=json.dumps(str(window_id)), token=json.dumps(token)
            )
            script = self._tag_script(script)
            # If we have a timestamp, log it (KWin scripts don't directly use timestamps,
            # but having it in logs helps debugging)
            if timestamp:
                logger.info(
                    f"_run_window_script: activation requested with timestamp {timestamp}ms"
                )

            # Unload and remove the previous one-shot (long since consumed);
            # only scripts owned by this instance are ever unloaded. DO NOT
            # delete it right after run(): KWin's Script::run() reads the
            # file on a worker thread, so deleting it here makes KWin
            # execute an empty script (silent no-op).
            self._unload_script(self.plugin_name(_ACTIVATE_PLUGIN), self._oneshot_tmp)
            self._remove_file(self._oneshot_tmp)
            tmp = self._write_tmp(script, suffix="_winctl.js")
            self._oneshot_tmp = tmp
            script_id = self._load_script(tmp, self.plugin_name(_ACTIVATE_PLUGIN))
            if script_id < 0:
                return False
            # /Scripting start is the path proven to execute scripts here;
            # run() on /Scripting/Script<id> returned success yet never ran
            # the script (it then ran on the NEXT start, e.g. at dock restart).
            self._run_script(script_id)
            # Safety net ONLY: normal cleanup happens in _on_oneshot_done
            # as soon as the script itself confirms completion. This bound
            # is not the primary mechanism, just a last-resort cleanup.
            QTimer.singleShot(3000, lambda: self._finish_oneshot(gen, tmp, token))
            return True
        except (RuntimeError, ValueError, OSError) as e:
            logger.error(f"KWinBackend window control for {window_id}: {e}")
            return False

    def _on_oneshot_done(self, token: str):
        """OneShotDone callback: the script ran; clean it up immediately."""
        status = ""
        for prefix in ("found:", "notfound:"):
            if token.startswith(prefix):
                status, token = prefix[:-1], token[len(prefix) :]
                break
        instance, _, gen_str = token.rpartition(":")
        if instance != self.instance_id or not gen_str.isdigit():
            logger.debug(f"OneShotDone: ignoring foreign/invalid token {token!r}")
            return
        gen = int(gen_str)
        callback = self._raise_not_found.pop(gen, None)
        if status == "notfound" and callback is not None:
            callback()
        self._finish_oneshot(gen, self._oneshot_tmp, token)

    # ------------------------------------------------------------------ #
    #  D-Bus registration
    # ------------------------------------------------------------------ #

    def _register_service(self):
        # Request the service name (may already be owned by a stale dock instance)
        if not self._bus.isConnected():
            raise RuntimeError("Session bus not connected")

        # KWin scripts deliver window events via callDBus to this well-known
        # name, so we MUST own it. If a stale dock instance still holds it,
        # registration fails — the retry timer in _ensure_service will keep
        # trying until we own it, then re-arm the monitor.
        got_name = self._bus.registerService(_SERVICE)
        if got_name:
            self._service_ok = True
        else:
            logger.warning(
                f"KWinBackend: could not yet own D-Bus name {_SERVICE} "
                f"(held by another instance?); retrying every 5s"
            )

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
        """Start all loaded scripts via /Scripting start (Plasma 6 reliable path).

        The older Script<n>/run() path works inconsistently for dynamically
        loaded scripts; /Scripting start runs every loaded script and is the
        documented reload mechanism.
        """
        iface = self._scripting_iface()
        reply = iface.call("start")
        if reply.type() == QDBusMessage.MessageType.ErrorMessage:
            logger.warning(f"/Scripting start failed: {reply.errorMessage()}")
        else:
            logger.debug(f"/Scripting start ok (script_id={script_id})")

    def _finish_oneshot(self, gen: int, tmp: str | None, token: str):
        """Unload the one-shot once it has run (callback or safety net)."""
        # No found/notfound report arrived (or the script was superseded):
        # assume nothing was raised.
        callback = self._raise_not_found.pop(gen, None)
        if callback is not None:
            callback()
        if gen != self._oneshot_gen:
            return  # a newer one-shot owns the plugin name now
        if gen <= self._oneshot_done_gen:
            return  # already cleaned up via the OneShotDone callback
        self._oneshot_done_gen = gen
        logger.debug(f"one-shot gen={gen} finished (token={token}); unloading")
        self._unload_script(self.plugin_name(_ACTIVATE_PLUGIN), tmp)
        self._remove_file(tmp)
        if self._oneshot_tmp == tmp:
            self._oneshot_tmp = None

    @staticmethod
    def _remove_file(path):
        if path and os.path.exists(path):
            try:
                os.unlink(path)
            except OSError:
                pass

    def _unload_script(self, plugin: str, path: str | None = None) -> str | None:
        """Unload the KWin script named `plugin` only if this instance owns it.

        Ownership is decided from the script file's embedded instance UUID
        (Task 3.1.5):

        - Parsed owner == this instance's UUID -> unload.
        - No owner (missing/unreadable/untagged file) but the plugin name
          is scoped to this instance's UUID -> unload (only this instance
          can have loaded a script under that name).
        - Parsed owner belongs to another (possibly still running)
          instance -> log and skip; stale/foreign scripts are left alone.

        Returns the parsed owner UUID (None when no tag was found).
        """
        owner = read_script_instance_id(path) if path else None
        if path:
            logger.debug(
                f"unloadScript({plugin}): script file owned by "
                f"instance {owner!r} (this instance: {self.instance_id!r})"
            )
        if owner is not None and owner != self.instance_id:
            logger.info(
                f"unloadScript({plugin}): skipping — script belongs to "
                f"instance {owner}, not this one"
            )
            return owner
        if owner is None and not plugin.endswith(self.instance_id):
            logger.info(
                f"unloadScript({plugin}): skipping — no UUID tag and "
                f"plugin name not scoped to this instance"
            )
            return None
        iface = self._scripting_iface()
        reply = iface.call("unloadScript", plugin)
        if reply.type() == QDBusMessage.MessageType.ErrorMessage:
            logger.debug(f"unloadScript({plugin}): {reply.errorMessage()}")
        return owner

    def _write_tmp(self, content: str, suffix: str = ".js") -> str:
        runtime_dir = os.environ.get("XDG_RUNTIME_DIR", tempfile.gettempdir())
        fd, path = tempfile.mkstemp(suffix=suffix, dir=runtime_dir)
        with os.fdopen(fd, "w") as f:
            f.write(content)
        return path

    def _load_monitor(self):
        old = self._monitor_tmp  # re-arm is called several times
        # Unload our previous monitor first (UUID-filtered); the old
        # file is removed afterwards.
        self._unload_script(self.plugin_name(_MONITOR_PLUGIN), old)
        self._remove_file(old)
        self._monitor_tmp = self._write_tmp(
            self._tag_script(_MONITOR_SCRIPT), suffix="_monitor.js"
        )
        script_id = self._load_script(
            self._monitor_tmp, self.plugin_name(_MONITOR_PLUGIN)
        )
        if script_id < 0:
            logger.warning(
                "KWinBackend: failed to load monitor script — running-app tracking disabled"
            )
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
            # Map desktop_path -> list of (window_id, title) tuples
            apps: dict[str, list[tuple[str, str]]] = {}
            active = None
            for w in windows:
                desktop_path = self._index.match(
                    w.get("desktop", ""),
                    w.get("cls", ""),
                    w.get("name", ""),
                )
                wid = str(w["id"])
                title = w.get("caption", "")
                if desktop_path:
                    apps.setdefault(desktop_path, []).append((wid, title))
                else:
                    logger.debug(
                        f"KWinBackend: unmatched window "
                        f"desktop={w.get('desktop')!r} "
                        f"cls={w.get('cls')!r} "
                        f"name={w.get('name')!r}"
                    )
                if w.get("active"):
                    active = wid
            self._active_window = active
            self.windows_changed.emit(apps)
            logger.info(
                f"KWinBackend: {len(windows)} windows tracked, "
                f"{len(apps)} matched to desktop entries"
            )
        except (ValueError, json.JSONDecodeError, KeyError) as e:
            logger.error(f"KWinBackend._on_raw: {e}")
