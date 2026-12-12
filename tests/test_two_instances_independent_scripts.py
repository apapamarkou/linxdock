"""Task 3.1.8 — two dock instances manage their KWin scripts independently.

The original task asked for a manual test: start two dock instances in a
real KWin Wayland session and verify each unloads only its own scripts.
This module automates that verification at two levels:

1. Simulation (always runs): two KWinBackend instances share one mocked
   /Scripting D-Bus interface; scripts are tagged with each instance's
   UUID and stopping one instance never issues unloadScript for the
   other's plugin names.
2. Live (skipped when org.kde.KWin is unavailable): the same scenario
   against the real KWin scripting API, checking isScriptLoaded before
   and after stopping instance A.
"""

from unittest.mock import Mock

import pytest

# ---------------------------------------------------------------------------
# Simulation: two backends, shared mocked KWin scripting interface
# ---------------------------------------------------------------------------


def _ok_reply(script_id=1):
    """Mock D-Bus reply that behaves like a successful loadScript response."""
    reply = Mock()
    reply.type.return_value = "ReplyMessage"  # != ErrorMessage
    reply.arguments.return_value = [script_id]
    return reply


def test_two_instances_isolated_unload_simulation(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    (tmp_path / "run").mkdir(parents=True)
    from linxdock.kwin_backend import KWinBackend, parse_script_uuid

    shared_iface = Mock()  # both instances talk to the same "KWin"
    shared_iface.call = Mock(side_effect=lambda *a: _ok_reply())

    a = KWinBackend(desktop_index=Mock())
    b = KWinBackend(desktop_index=Mock())
    a._scripting_iface = Mock(return_value=shared_iface)
    b._scripting_iface = Mock(return_value=shared_iface)

    # Distinct UUIDs, distinct plugin names.
    assert a.instance_id != b.instance_id
    assert a.plugin_name("linxdock_monitor") != b.plugin_name("linxdock_monitor")

    # Each instance loads a monitor script, tagged with its own UUID.
    for be in (a, b):
        be._load_monitor()
    a_file, b_file = a._monitor_tmp, b._monitor_tmp
    with open(a_file) as f:
        assert parse_script_uuid(f.read()) == a.instance_id
    with open(b_file) as f:
        assert parse_script_uuid(f.read()) == b.instance_id

    # KWin saw loadScript for both instance-scoped plugin names.
    loaded = [
        c.args for c in shared_iface.call.call_args_list if c.args[0] == "loadScript"
    ]
    assert a.plugin_name("linxdock_monitor") in [args[2] for args in loaded]
    assert b.plugin_name("linxdock_monitor") in [args[2] for args in loaded]

    shared_iface.call.reset_mock()

    # Instance A shuts down.
    a._registered = False
    a._service_retry_timer = Mock()
    a.stop()

    unloaded = [
        c.args[1]
        for c in shared_iface.call.call_args_list
        if c.args[0] == "unloadScript"
    ]
    assert a.plugin_name("linxdock_monitor") in unloaded
    # B's scripts were NOT touched by A's shutdown.
    assert b.plugin_name("linxdock_monitor") not in unloaded
    assert b.plugin_name("linxdock_activate") not in unloaded
    # B's script file survives on disk.
    import os

    assert os.path.exists(b_file)

    # B can still unload its own script afterwards.
    b._registered = False
    b._service_retry_timer = Mock()
    shared_iface.call.reset_mock()
    b.stop()
    unloaded_b = [
        c.args[1]
        for c in shared_iface.call.call_args_list
        if c.args[0] == "unloadScript"
    ]
    assert b.plugin_name("linxdock_monitor") in unloaded_b
    assert a.plugin_name("linxdock_monitor") not in unloaded_b


# ---------------------------------------------------------------------------
# Live: real KWin scripting API, when a Plasma session is present
# ---------------------------------------------------------------------------


def _kwin_scripting_available():
    try:
        from PyQt6.QtDBus import QDBusConnection, QDBusInterface
    except ImportError:
        return False
    bus = QDBusConnection.sessionBus()
    if not bus.isConnected():
        return False
    iface = QDBusInterface("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", bus)
    reply = iface.call("isScriptLoaded", "definitely_not_loaded_xyz")
    return reply.type().name != "ErrorMessage"


def test_two_instances_independent_live(tmp_path, monkeypatch):
    if not _kwin_scripting_available():
        pytest.skip("org.kde.KWin scripting API not on the session bus")

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    from linxdock.kwin_backend import KWinBackend

    a = KWinBackend(desktop_index=Mock(), instance_id=None)
    b = KWinBackend(desktop_index=Mock(), instance_id=None)

    def is_loaded(plugin):
        be = a if plugin.endswith(a.instance_id) else b
        reply = be._scripting_iface().call("isScriptLoaded", plugin)
        assert reply.type().name != "ErrorMessage", reply.errorMessage()
        args = reply.arguments()
        return bool(args and args[0])

    a_plugin = a.plugin_name("linxdock_monitor")
    b_plugin = b.plugin_name("linxdock_monitor")

    a._load_monitor()
    b._load_monitor()

    assert is_loaded(a_plugin), "instance A monitor not loaded in KWin"
    assert is_loaded(b_plugin), "instance B monitor not loaded in KWin"

    # Stop instance A: only A's script must be unloaded from KWin.
    a._registered = False  # never registered; avoid touching the bus name
    a._service_retry_timer = Mock()
    a.stop()

    assert not is_loaded(a_plugin), "A's script still loaded after A stopped"
    assert is_loaded(b_plugin), "B's script was unloaded by A's shutdown"

    # B's monitor file is still on disk and owned by B.
    import os

    assert os.path.exists(b._monitor_tmp)

    # B stops: its script is unloaded too.
    b._registered = False
    b._service_retry_timer = Mock()
    b.stop()
    assert not is_loaded(b_plugin)
