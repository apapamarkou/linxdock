"""Tests for KWinBackend."""

import os
from unittest.mock import Mock


def test_kwin_backend_no_wait_method():
    """Verify KWinBackend doesn't have wait() method.

    This test prevents regression of the shutdown crash bug where
    main.py incorrectly called kwin_backend.wait(1000).
    KWinBackend is a QObject, not a QThread, and has no wait() method.
    """
    from linxdock.kwin_backend import KWinBackend

    # Mock the desktop_index parameter to avoid dependencies
    mock_desktop_index = Mock()

    # Create a KWinBackend instance
    backend = KWinBackend(desktop_index=mock_desktop_index)

    # Verify it does not have a wait() method
    assert not hasattr(
        backend, "wait"
    ), "KWinBackend should not have a wait() method (it's a QObject, not a QThread)"


def test_instance_uuid_generated_per_backend():
    """Each KWinBackend gets a unique instance UUID; explicit IDs are honored."""
    import uuid as uuid_mod

    from linxdock.kwin_backend import KWinBackend, new_instance_uuid

    assert uuid_mod.UUID(new_instance_uuid())  # valid UUID string

    b1 = KWinBackend(desktop_index=Mock())
    b2 = KWinBackend(desktop_index=Mock())
    assert b1.instance_id != b2.instance_id
    assert uuid_mod.UUID(b1.instance_id)

    b3 = KWinBackend(desktop_index=Mock(), instance_id="fixed-id")
    assert b3.instance_id == "fixed-id"
    assert b3.plugin_name("linxdock_monitor") == "linxdock_monitor_fixed-id"


def test_instance_id_written_to_state_file(tmp_path, monkeypatch):
    """save_instance_id writes the UUID to instance.id in the state dir."""
    from linxdock.kwin_backend import (
        get_instance_id_path,
        new_instance_uuid,
        save_instance_id,
    )

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    uid = new_instance_uuid()
    assert save_instance_id(uid) is True
    state_file = tmp_path / "linxdock" / "instance.id"
    assert state_file.exists()
    assert state_file.read_text(encoding="utf-8").strip() == uid
    assert get_instance_id_path() == state_file


def test_backend_init_persists_instance_id(tmp_path, monkeypatch):
    """Creating a KWinBackend writes its instance UUID to the state file."""
    from linxdock.kwin_backend import KWinBackend

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    backend = KWinBackend(desktop_index=Mock())
    state_file = tmp_path / "linxdock" / "instance.id"
    assert state_file.exists()
    assert state_file.read_text(encoding="utf-8").strip() == backend.instance_id


def test_save_instance_id_survives_unwritable_state_dir(tmp_path, monkeypatch):
    """An unwritable state dir only logs a warning; the dock still runs."""
    blocker = tmp_path / "blocker"
    blocker.write_text("not a dir", encoding="utf-8")
    monkeypatch.setenv("XDG_STATE_HOME", str(blocker))

    from linxdock.kwin_backend import save_instance_id

    assert save_instance_id("deadbeef") is False


def test_tag_script_embeds_parseable_uuid():
    """_tag_script prefixes content with a machine-parseable UUID comment."""
    from linxdock.kwin_backend import (
        INSTANCE_UUID_MARKER,
        KWinBackend,
        parse_script_uuid,
    )

    b = KWinBackend(desktop_index=Mock(), instance_id="ab12cd34")
    tagged = b._tag_script("(function() {})();\n")
    assert tagged.startswith(f"// {INSTANCE_UUID_MARKER}: ab12cd34\n")
    assert parse_script_uuid(tagged) == "ab12cd34"


def test_parse_script_uuid_negative_cases():
    """Untagged or malformed content yields None; first tag wins."""
    from linxdock.kwin_backend import parse_script_uuid

    assert parse_script_uuid("(function() {})();\n") is None
    assert parse_script_uuid("// linxdock-instance-uuid: \n") is None
    assert parse_script_uuid("random text") is None
    two = "// linxdock-instance-uuid: first\n// linxdock-instance-uuid: second\n"
    assert parse_script_uuid(two) == "first"
    # tolerant of spacing variations
    assert parse_script_uuid("//   linxdock-instance-uuid:   spaced  \n") == "spaced"


def test_one_shot_script_tagged_and_scoped():
    """activate() writes a UUID-tagged file under an instance-scoped plugin."""
    from linxdock.kwin_backend import KWinBackend, parse_script_uuid

    b = KWinBackend(desktop_index=Mock(), instance_id="sc0ped1d")
    b._write_tmp = Mock(return_value="/tmp/fake.js")
    b._remove_file = Mock()
    b._unload_script = Mock()
    b._load_script = Mock(return_value=7)
    b._run_script = Mock()

    assert b.activate("{win-1}") is True

    content = b._write_tmp.call_args[0][0]
    assert parse_script_uuid(content) == "sc0ped1d"
    plugin = b._load_script.call_args[0][1]
    assert plugin == "linxdock_activate_sc0ped1d"
    b._unload_script.assert_called_with(plugin, None)


def test_monitor_script_tagged_and_scoped():
    """_load_monitor writes a UUID-tagged file under an instance-scoped plugin."""
    from linxdock.kwin_backend import KWinBackend, parse_script_uuid

    b = KWinBackend(desktop_index=Mock(), instance_id="m0nit0r")
    b._remove_file = Mock()
    b._write_tmp = Mock(return_value="/tmp/fake_monitor.js")
    b._unload_script = Mock()
    b._load_script = Mock(return_value=3)
    b._run_script = Mock()

    b._load_monitor()

    content = b._write_tmp.call_args[0][0]
    assert parse_script_uuid(content) == "m0nit0r"
    plugin = b._load_script.call_args[0][1]
    assert plugin == "linxdock_monitor_m0nit0r"
    b._unload_script.assert_called_with(plugin, None)


def test_two_instances_tag_distinctly():
    """Scripts from two instances carry their own UUIDs and plugin names."""
    from linxdock.kwin_backend import KWinBackend, parse_script_uuid

    b1 = KWinBackend(desktop_index=Mock(), instance_id="11111111")
    b2 = KWinBackend(desktop_index=Mock(), instance_id="22222222")
    assert parse_script_uuid(b1._tag_script("x")) == "11111111"
    assert parse_script_uuid(b2._tag_script("x")) == "22222222"
    assert b1.plugin_name("linxdock_monitor") != b2.plugin_name("linxdock_monitor")


# ------------------------------------------------------------------ #
# Task 3.1.4: script metadata parsing when unloading
# ------------------------------------------------------------------ #


def _fake_iface():
    """A Mock /Scripting D-Bus interface whose calls never error."""
    iface = Mock()
    iface.call.return_value = Mock()  # reply.type() != ErrorMessage
    return iface


def test_read_script_instance_id(tmp_path):
    """read_script_instance_id parses the UUID tag from a script file."""
    from linxdock.kwin_backend import read_script_instance_id

    tagged = tmp_path / "a_winctl.js"
    tagged.write_text(
        "// linxdock-instance-uuid: cafe42\n(function() {})();\n", encoding="utf-8"
    )
    assert read_script_instance_id(str(tagged)) == "cafe42"

    untagged = tmp_path / "b_winctl.js"
    untagged.write_text("(function() {})();\n", encoding="utf-8")
    assert read_script_instance_id(str(untagged)) is None

    assert read_script_instance_id(str(tmp_path / "missing.js")) is None


def test_find_linxdock_script_files(tmp_path, monkeypatch):
    """The temp-dir scan finds linxdock scripts and their owner UUIDs."""
    import tempfile as tempfile_mod

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    fallback = tmp_path / "fallback"
    monkeypatch.setattr(tempfile_mod, "gettempdir", lambda: str(fallback))
    # kwin_backend imported AFTER env is in place would matter only for
    # module-level constants; here the scan reads env at call time.

    (tmp_path / "a_winctl.js").write_text(
        "// linxdock-instance-uuid: old1\nx\n", encoding="utf-8"
    )
    (tmp_path / "b_monitor.js").write_text(
        "// linxdock-instance-uuid: cur9\nx\n", encoding="utf-8"
    )
    (tmp_path / "c_unrelated.js").write_text("x\n", encoding="utf-8")
    (tmp_path / "d_winctl.js").write_text("untagged\n", encoding="utf-8")

    from linxdock.kwin_backend import find_linxdock_script_files

    found = dict(find_linxdock_script_files())
    assert found[str(tmp_path / "a_winctl.js")] == "old1"
    assert found[str(tmp_path / "b_monitor.js")] == "cur9"
    assert found[str(tmp_path / "d_winctl.js")] is None
    assert str(tmp_path / "c_unrelated.js") not in found


def test_unload_script_skips_foreign_owner(tmp_path, monkeypatch):
    """A script owned by another instance is logged and NOT unloaded."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    from linxdock.kwin_backend import KWinBackend

    b = KWinBackend(desktop_index=Mock(), instance_id="mine1")
    foreign = tmp_path / "s_winctl.js"
    foreign.write_text(
        "// linxdock-instance-uuid: other9\n(function() {})();\n",
        encoding="utf-8",
    )
    iface = _fake_iface()
    b._scripting_iface = Mock(return_value=iface)

    plugin = b.plugin_name("linxdock_activate")
    owner = b._unload_script(plugin, str(foreign))

    assert owner == "other9"
    assert iface.call.call_count == 0  # foreign script left alone

    # No path / unreadable path, but plugin scoped to our UUID ->
    # clearly ours: unload still attempted.
    assert b._unload_script(plugin) is None
    assert b._unload_script(plugin, str(tmp_path / "gone.js")) is None
    assert iface.call.call_count == 2
    assert iface.call.call_args_list[0].args == ("unloadScript", plugin)


def test_unload_script_unloads_own_tagged_file(tmp_path, monkeypatch):
    """A script tagged with our UUID is unloaded."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    from linxdock.kwin_backend import KWinBackend

    b = KWinBackend(desktop_index=Mock(), instance_id="mine2")
    own = tmp_path / "o_winctl.js"
    own.write_text(
        "// linxdock-instance-uuid: mine2\n(function() {})();\n",
        encoding="utf-8",
    )
    iface = _fake_iface()
    b._scripting_iface = Mock(return_value=iface)

    plugin = b.plugin_name("linxdock_activate")
    owner = b._unload_script(plugin, str(own))

    assert owner == "mine2"
    assert iface.call.call_args.args == ("unloadScript", plugin)


def test_unload_script_skips_untagged_unscoped_plugin(tmp_path, monkeypatch):
    """Untagged file under a plugin name not scoped to us is skipped."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    from linxdock.kwin_backend import KWinBackend

    b = KWinBackend(desktop_index=Mock(), instance_id="mine3")
    untagged = tmp_path / "u_winctl.js"
    untagged.write_text("(function() {})();\n", encoding="utf-8")
    iface = _fake_iface()
    b._scripting_iface = Mock(return_value=iface)

    owner = b._unload_script("linxdock_activate", str(untagged))

    assert owner is None
    assert iface.call.call_count == 0


def test_start_leaves_stale_scripts_alone(tmp_path, monkeypatch):
    """start() must not unload one-shot scripts owned by other instances."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    (tmp_path / "run").mkdir(parents=True)
    stale = tmp_path / "run" / "stale_winctl.js"
    stale.write_text(
        "// linxdock-instance-uuid: ghost0\n(function() {})();\n",
        encoding="utf-8",
    )

    from linxdock.kwin_backend import KWinBackend

    b = KWinBackend(desktop_index=Mock(), instance_id="alive1")
    b._unload_script = Mock()
    b._register_service = Mock()
    b._load_monitor = Mock()
    b._service_retry_timer = Mock()

    b.start()

    b._unload_script.assert_not_called()
    # The stale file itself is untouched (left for its owner to manage).
    assert stale.exists()


def test_stop_passes_known_script_paths_to_unload(tmp_path, monkeypatch):
    """stop() parses metadata of the monitor/one-shot files it unloads."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    from linxdock.kwin_backend import KWinBackend

    b = KWinBackend(desktop_index=Mock(), instance_id="st0pid")
    b._unload_script = Mock(return_value=b.instance_id)
    b._registered = False
    b._remove_file = Mock()
    b._service_retry_timer = Mock()
    b._monitor_tmp = str(tmp_path / "m_monitor.js")
    b._oneshot_tmp = str(tmp_path / "o_winctl.js")

    b.stop()

    unloaded = [(c.args[0], c.args[1]) for c in b._unload_script.call_args_list]
    assert (b.plugin_name("linxdock_monitor"), b._monitor_tmp) in unloaded
    assert (b.plugin_name("linxdock_activate"), b._oneshot_tmp) in unloaded


def test_stop_unloads_only_own_scripts(tmp_path, monkeypatch):
    """stop() unloads own-tagged scripts but leaves foreign ones alone."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    from linxdock.kwin_backend import KWinBackend

    b = KWinBackend(desktop_index=Mock(), instance_id="st0pme")
    foreign_monitor = tmp_path / "f_monitor.js"
    foreign_monitor.write_text(
        "// linxdock-instance-uuid: other77\nx\n", encoding="utf-8"
    )
    own_oneshot = tmp_path / "o_winctl.js"
    own_oneshot.write_text("// linxdock-instance-uuid: st0pme\nx\n", encoding="utf-8")
    b._monitor_tmp = str(foreign_monitor)
    b._oneshot_tmp = str(own_oneshot)
    b._registered = False
    b._remove_file = Mock()
    b._service_retry_timer = Mock()
    iface = _fake_iface()
    b._scripting_iface = Mock(return_value=iface)

    b.stop()

    unloaded_plugins = [c.args[1] for c in iface.call.call_args_list]
    assert b.plugin_name("linxdock_monitor") not in unloaded_plugins
    assert b.plugin_name("linxdock_activate") in unloaded_plugins
    # Own files are still cleaned up from disk.
    b._remove_file.assert_any_call(b._monitor_tmp)
    b._remove_file.assert_any_call(b._oneshot_tmp)


def test_oneshot_callback_triggers_immediate_cleanup(tmp_path, monkeypatch):
    """OneShotDone unloads and removes the one-shot without waiting."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    from linxdock.kwin_backend import KWinBackend

    b = KWinBackend(desktop_index=Mock(), instance_id="cb1")
    b._write_tmp = Mock(return_value=str(tmp_path / "o_winctl.js"))
    b._remove_file = Mock()
    b._unload_script = Mock(return_value=b.instance_id)
    b._load_script = Mock(return_value=7)
    b._run_script = Mock()

    assert b.activate("{win-1}") is True
    gen = b._oneshot_gen
    token = f"{b.instance_id}:{gen}"
    tmp_at_callback = b._oneshot_tmp

    b._on_oneshot_done(token)

    b._unload_script.assert_called_with(
        b.plugin_name("linxdock_activate"), tmp_at_callback
    )
    # Idempotent: a second delivery (or the safety net) is a no-op.
    b._unload_script.reset_mock()
    b._on_oneshot_done(token)
    b._finish_oneshot(gen, b._oneshot_tmp, token)
    b._unload_script.assert_not_called()


def test_oneshot_callback_ignores_foreign_tokens(tmp_path, monkeypatch):
    """Tokens from another instance or malformed are ignored."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    from linxdock.kwin_backend import KWinBackend

    b = KWinBackend(desktop_index=Mock(), instance_id="cb2")
    b._unload_script = Mock()
    b._remove_file = Mock()
    b._oneshot_gen = 3
    b._oneshot_tmp = str(tmp_path / "o_winctl.js")

    b._on_oneshot_done("other-instance:3")
    b._on_oneshot_done("garbage")
    b._on_oneshot_done("cb2:not-a-number")

    b._unload_script.assert_not_called()


def test_oneshot_script_embeds_completion_token():
    """The generated script reports its token via OneShotDone callDBus."""
    import json as json_mod

    from linxdock.kwin_backend import KWinBackend

    b = KWinBackend(desktop_index=Mock(), instance_id="tok3n")
    for tmpl_call in (b.activate, b.minimize, b.close):
        b._write_tmp = Mock(return_value="/tmp/fake.js")
        b._remove_file = Mock()
        b._unload_script = Mock()
        b._load_script = Mock(return_value=9)
        b._run_script = Mock()
        assert tmpl_call("{win-9}") is True
        content = b._write_tmp.call_args[0][0]
        expected = json_mod.dumps(f"{b.instance_id}:{b._oneshot_gen}")
        assert f'"OneShotDone", {expected})' in content
        assert "OneShotDone" in content


# ------------------------------------------------------------------ #
# Task 3.1.7: UUID generation / instance-id lifecycle
# ------------------------------------------------------------------ #


def test_instance_id_stable_across_calls(tmp_path, monkeypatch):
    """The instance UUID stays the same across calls within one instance."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    from linxdock.kwin_backend import KWinBackend, get_instance_id_path

    b = KWinBackend(desktop_index=Mock())
    first = b.instance_id
    for _ in range(5):
        assert b.instance_id == first
        assert b.plugin_name("linxdock_monitor").endswith(first)
        assert b._tag_script("x").startswith(f"// linxdock-instance-uuid: {first}\n")
    # Persisted copy on disk matches the in-memory id.
    assert get_instance_id_path().read_text(encoding="utf-8").strip() == first


def test_new_uuid_differs_after_state_file_removed(tmp_path, monkeypatch):
    """A fresh instance after removing instance.id gets a different UUID."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    from linxdock.kwin_backend import KWinBackend, get_instance_id_path

    b1 = KWinBackend(desktop_index=Mock())
    old_id = b1.instance_id

    state_file = get_instance_id_path()
    assert state_file.exists()
    state_file.unlink()

    b2 = KWinBackend(desktop_index=Mock())
    assert b2.instance_id != old_id
    # Both are valid UUIDs.
    import uuid as uuid_mod

    uuid_mod.UUID(b2.instance_id)
    # The state file now holds the new id.
    assert state_file.read_text(encoding="utf-8").strip() == b2.instance_id


def test_unload_only_scripts_matching_current_uuid(tmp_path, monkeypatch):
    """Unload succeeds for our UUID, skips for foreign, skips untagged+unscoped."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    from linxdock.kwin_backend import KWinBackend, parse_script_uuid

    b = KWinBackend(desktop_index=Mock(), instance_id="c0ffee")
    iface = _fake_iface()
    b._scripting_iface = Mock(return_value=iface)

    def _script_file(name, tag):
        f = tmp_path / name
        body = "(function() {})();\n"
        if tag:
            body = f"// linxdock-instance-uuid: {tag}\n" + body
        f.write_text(body, encoding="utf-8")
        return f

    own = _script_file("own.js", "c0ffee")
    foreign = _script_file("foreign.js", "d00d00")
    untagged = _script_file("untagged.js", None)

    plugin = b.plugin_name("linxdock_activate")
    assert b._unload_script(plugin, str(own)) == "c0ffee"
    assert iface.call.call_count == 1

    assert b._unload_script(plugin, str(foreign)) == "d00d00"
    assert iface.call.call_count == 1  # foreign owner: still unloaded once total

    assert b._unload_script("linxdock_activate", str(untagged)) is None
    assert iface.call.call_count == 1  # untagged + unscoped: never unloaded

    # Embedded metadata in the one-shot script carries our UUID.
    b._write_tmp = Mock(return_value="/tmp/fake.js")
    b._remove_file = Mock()
    b._unload_script = Mock()
    b._load_script = Mock(return_value=1)
    b._run_script = Mock()
    assert b.activate("{w}") is True
    assert parse_script_uuid(b._write_tmp.call_args[0][0]) == "c0ffee"


# ------------------------------------------------------------------ #
# Task 4.2.1: start/stop lifecycle, load/unload, error handling
# (basic versions of the tests expanded in 4.2.2-4.2.4)
# ------------------------------------------------------------------ #


def _make_mock_bus():
    """A Mock session bus whose registration calls always succeed."""
    bus = Mock()
    bus.isConnected.return_value = True
    bus.registerService.return_value = True
    bus.registerObject.return_value = True
    bus.unregisterObject.return_value = True
    bus.unregisterService.return_value = True
    return bus


def _error_reply(msg="KWin exploded"):
    """A Mock D-Bus reply that behaves like an error message."""
    from PyQt6.QtDBus import QDBusMessage

    reply = Mock()
    reply.type.return_value = QDBusMessage.MessageType.ErrorMessage
    reply.errorMessage.return_value = msg
    return reply


def _make_backend(tmp_path, monkeypatch, instance_id="lifecyc1", bus=None):
    """Construct a KWinBackend against a mocked session bus."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    (tmp_path / "run").mkdir(parents=True, exist_ok=True)
    import linxdock.kwin_backend as kb

    if bus is None:
        bus = _make_mock_bus()
    conn = Mock()
    conn.sessionBus.return_value = bus
    monkeypatch.setattr(kb, "QDBusConnection", conn)
    # Keep the 3s one-shot cleanup timer from firing in later tests.
    monkeypatch.setattr("linxdock.kwin_backend.QTimer.singleShot", lambda *a, **k: None)
    # Re-bind the instance to our bus mock (the patched class returns a
    # plain Mock from sessionBus(); we want a controlled one).
    backend = kb.KWinBackend(desktop_index=Mock(), instance_id=instance_id)
    backend._bus = bus
    return backend, bus


def test_constructor_initializes_default_state(tmp_path, monkeypatch):
    """A fresh backend starts unregistered, unowned, with no scripts."""
    b, _bus = _make_backend(tmp_path, monkeypatch, instance_id="init0001")
    assert b._registered is False
    assert b._service_ok is False
    assert b._monitor_tmp is None
    assert b._oneshot_tmp is None
    assert b._active_window is None
    assert b._plasma_windows == {}
    assert b._dbus_obj is not None
    assert b._service_retry_timer.interval() == 5000


def test_register_service_success_owns_name_and_object(tmp_path, monkeypatch):
    """_register_service owns the D-Bus name and registers the object."""
    from linxdock.kwin_backend import _PATH, _SERVICE

    b, bus = _make_backend(tmp_path, monkeypatch, instance_id="reg01")
    b._register_service()
    bus.registerService.assert_called_once_with(_SERVICE)
    assert bus.registerObject.call_args.args[:2] == (_PATH, "io.github.linxdock.KWin")
    assert b._registered is True
    assert b._service_ok is True


def test_register_service_raises_when_object_registration_fails(tmp_path, monkeypatch):
    """registerObject returning False raises RuntimeError (caught by start)."""
    b, bus = _make_backend(tmp_path, monkeypatch, instance_id="reg02")
    bus.registerObject.return_value = False
    import pytest

    with pytest.raises(RuntimeError):
        b._register_service()


# --- test_start_stop (task 4.2.2) ------------------------------------ #


def _kwin_iface(script_id=21):
    """A Mock /Scripting interface whose loadScript replies carry a script id."""
    reply = Mock()
    reply.type.return_value = "ReplyMessage"  # != ErrorMessage
    reply.arguments.return_value = [script_id]
    iface = Mock()
    iface.call.return_value = reply
    return iface


def test_start_stop(tmp_path, monkeypatch):
    """start() registers the D-Bus service and loads (and runs) the monitor
    script through KWin's /Scripting interface; stop() unloads both the
    monitor and one-shot scripts, unregisters the D-Bus object and service,
    and removes the temp files from disk. No wait() exists to be called."""
    from linxdock.kwin_backend import _PATH, _SERVICE

    b, bus = _make_backend(tmp_path, monkeypatch, instance_id="st0pst0p")

    iface = _kwin_iface(script_id=21)
    b._scripting_iface = Mock(return_value=iface)
    b._service_retry_timer = Mock()

    # Sanity: KWinBackend is a QObject — there is no wait() to call.
    assert not hasattr(b, "wait")

    b.start()

    # start(): D-Bus service + object registered, name owned.
    bus.registerService.assert_called_once_with(_SERVICE)
    assert bus.registerObject.call_args.args[:2] == (_PATH, "io.github.linxdock.KWin")
    assert b._registered is True
    assert b._service_ok is True
    b._service_retry_timer.start.assert_not_called()

    # start(): monitor script written, tagged, loaded and run via /Scripting.
    assert b._monitor_tmp is not None
    monitor_plugin = b.plugin_name("linxdock_monitor")
    load_calls = [c for c in iface.call.call_args_list if c.args[0] == "loadScript"]
    assert len(load_calls) == 1
    assert load_calls[0].args[1] == b._monitor_tmp
    assert load_calls[0].args[2] == monitor_plugin
    assert any(c.args[0] == "start" for c in iface.call.call_args_list)
    from linxdock.kwin_backend import read_script_instance_id

    assert read_script_instance_id(b._monitor_tmp) == b.instance_id

    monitor_tmp = b._monitor_tmp

    b.stop()

    # stop(): retry timer stopped, both scripts unloaded via KWin.
    b._service_retry_timer.stop.assert_called_once()
    unload_calls = [
        c.args for c in iface.call.call_args_list if c.args[0] == "unloadScript"
    ]
    assert monitor_plugin in [u[1] for u in unload_calls]
    assert b.plugin_name("linxdock_activate") in [u[1] for u in unload_calls]
    # stop(): D-Bus object and service unregistered exactly once.
    bus.unregisterObject.assert_called_once_with(_PATH)
    bus.unregisterService.assert_called_once_with(_SERVICE)
    assert b._registered is False
    # stop(): temp script file removed from disk.
    assert not os.path.exists(monitor_tmp)


def test_stop_is_idempotent(tmp_path, monkeypatch):
    """A second stop() neither raises nor re-unregisters; state stays clean."""
    from linxdock.kwin_backend import _PATH, _SERVICE

    b, bus = _make_backend(tmp_path, monkeypatch, instance_id="st0ptw1c")
    iface = _kwin_iface()
    b._scripting_iface = Mock(return_value=iface)
    b._service_retry_timer = Mock()

    b.start()
    b.stop()
    total_calls = len(iface.call.call_args_list)
    unregister_object_calls = bus.unregisterObject.call_count
    unregister_service_calls = bus.unregisterService.call_count

    b.stop()  # must not raise

    bus.unregisterObject.assert_called_once_with(_PATH)
    bus.unregisterService.assert_called_once_with(_SERVICE)
    assert bus.unregisterObject.call_count == unregister_object_calls
    assert bus.unregisterService.call_count == unregister_service_calls
    assert b._registered is False
    # No further script load/run churn from the second stop.
    assert not [
        c
        for c in iface.call.call_args_list[total_calls:]
        if c.args[0] in ("loadScript", "start")
    ]


def test_start_survives_registration_and_monitor_failures(tmp_path, monkeypatch):
    """Failures inside start() are logged, not raised; retries continue."""
    b, _bus = _make_backend(tmp_path, monkeypatch, instance_id="fail01")
    b._register_service = Mock(side_effect=RuntimeError("bus gone"))
    b._load_monitor = Mock(side_effect=OSError("disk full"))
    b._service_retry_timer = Mock()

    b.start()  # must not raise

    b._service_retry_timer.start.assert_called_once()  # name not owned yet


def test_start_retries_until_service_name_acquired(tmp_path, monkeypatch):
    """start() arms the retry timer when the service name is not owned."""
    b, _bus = _make_backend(tmp_path, monkeypatch, instance_id="retry01")

    def _no_name():
        b._service_ok = False  # registration "failed": someone else owns it

    b._register_service = Mock(side_effect=_no_name)
    b._load_monitor = Mock()
    b._service_retry_timer = Mock()

    b.start()
    b._service_retry_timer.start.assert_called_once()


def test_ensure_service_reacquires_name_and_rearms_monitor(tmp_path, monkeypatch):
    """Once the name is acquired, the retry stops and the monitor re-arms."""
    b, bus = _make_backend(tmp_path, monkeypatch, instance_id="retry02")
    b._service_retry_timer = Mock()
    b._load_monitor = Mock()
    bus.registerService.return_value = True

    b._service_ok = False
    b._ensure_service()

    assert b._service_ok is True
    b._service_retry_timer.stop.assert_called_once()
    b._load_monitor.assert_called_once()


def test_ensure_service_lost_name(tmp_path, monkeypatch):
    """A previously-owned name lost to another instance is flagged."""
    b, bus = _make_backend(tmp_path, monkeypatch, instance_id="lost01")
    b._service_retry_timer = Mock()
    bus.registerService.return_value = False
    b._service_ok = True

    b._ensure_service()

    assert b._service_ok is False
    b._service_retry_timer.stop.assert_not_called()


# --- basic test_activate_window (expanded in task 4.2.3) ------------- #


def test_activate_window(tmp_path, monkeypatch):
    """activate() loads a tagged one-shot and starts it via /Scripting."""
    import json as json_mod

    b, _bus = _make_backend(tmp_path, monkeypatch, instance_id="act0001")
    b._remove_file = Mock()
    b._unload_script = Mock()
    b._load_script = Mock(return_value=11)
    b._run_script = Mock()
    tmp = tmp_path / "run" / "o_winctl.js"
    b._write_tmp = Mock(return_value=str(tmp))

    assert b.activate("{11111111-2222-3333-4444-555555555555}") is True

    path, plugin = b._load_script.call_args.args
    assert path == str(tmp)
    assert plugin == b.plugin_name("linxdock_activate")
    b._run_script.assert_called_once_with(11)
    content = b._write_tmp.call_args[0][0]
    assert json_mod.dumps("{11111111-2222-3333-4444-555555555555}") in content


def test_activate_window_returns_false_when_load_fails(tmp_path, monkeypatch):
    """A failing loadScript makes activate() return False and never run."""
    b, _bus = _make_backend(tmp_path, monkeypatch, instance_id="act02")
    b._write_tmp = Mock(return_value=str(tmp_path / "o_winctl.js"))
    b._remove_file = Mock()
    b._unload_script = Mock()
    b._load_script = Mock(return_value=-1)
    b._run_script = Mock()

    assert b.activate("{win}") is False
    b._run_script.assert_not_called()


def _raise_folder_script(tmp_path, monkeypatch, folder, desktop_id, instance_id):
    b, _bus = _make_backend(tmp_path, monkeypatch, instance_id=instance_id)
    b._remove_file = Mock()
    b._unload_script = Mock()
    b._load_script = Mock(return_value=12)
    b._run_script = Mock()
    b._write_tmp = Mock(return_value=str(tmp_path / "o_winctl.js"))
    assert b.raise_window_for_folder(folder, desktop_id) is True
    b._run_script.assert_called_once_with(12)
    return b._write_tmp.call_args[0][0]


def test_raise_window_for_folder_script_filter_and_actions(tmp_path, monkeypatch):
    """Script embeds desktop id, folder caption filter, unminimize, desktop move, activeWindow."""
    import json as json_mod

    content = _raise_folder_script(
        tmp_path, monkeypatch, "Documents", "org.kde.dolphin", "rf0001"
    )
    assert json_mod.dumps("Documents") in content
    assert json_mod.dumps("org.kde.dolphin") in content
    assert "desktopFileName" in content
    assert "resourceClass" in content
    assert "caption.indexOf(folderName)" in content
    assert "w.minimized = false" in content
    assert "w.desktops = [workspace.currentDesktop]" in content
    assert "workspace.activeWindow = w" in content


def test_raise_window_for_folder_empty_desktop_id_matches_nothing(
    tmp_path, monkeypatch
):
    """An empty desktop id is embedded and the script guards on desktopId !== ''."""
    import json as json_mod

    content = _raise_folder_script(tmp_path, monkeypatch, "Docs", "", "rf0002")
    assert f"var desktopId = {json_mod.dumps('')}" in content
    assert 'desktopId !== ""' in content


def test_raise_window_for_folder_returns_false_when_load_fails(tmp_path, monkeypatch):
    b, _bus = _make_backend(tmp_path, monkeypatch, instance_id="rf0003")
    b._write_tmp = Mock(return_value=str(tmp_path / "o_winctl.js"))
    b._remove_file = Mock()
    b._unload_script = Mock()
    b._load_script = Mock(return_value=-1)
    b._run_script = Mock()
    assert b.raise_window_for_folder("Docs", "org.kde.dolphin") is False
    b._run_script.assert_not_called()


# --- test_script_lifecycle (task 4.2.4, expanded) --------------------- #


def test_script_lifecycle(tmp_path, monkeypatch):
    """Full KWin script lifecycle with mocked D-Bus.

    start() loads and runs a UUID-tagged monitor script; activate()
    loads and runs a one-shot; the OneShotDone callback unloads the
    one-shot immediately; stop() unloads only the scripts owned by
    this instance (never those of other instances) and is idempotent.
    """
    from linxdock.kwin_backend import (
        _PATH,
        _SERVICE,
        read_script_instance_id,
    )

    b, bus = _make_backend(tmp_path, monkeypatch, instance_id="lifec2")
    runtime = tmp_path / "run"
    # A stale one-shot left behind by a killed previous instance.
    stale = runtime / "stale_winctl.js"
    stale.write_text(
        "// linxdock-instance-uuid: deadbeef\n(function() {})();\n",
        encoding="utf-8",
    )
    capture = _install_fake_scripting_iface(monkeypatch, reply=_ok_reply(23))
    b._service_retry_timer = Mock()

    def all_calls():
        return [c for i in capture["ifaces"] for c in i.calls]

    # -- start: monitor written, tagged, loaded and run ---------------- #
    b.start()
    assert b._service_ok is True
    monitor_plugin = b.plugin_name("linxdock_monitor")
    monitor_tmp = b._monitor_tmp
    assert read_script_instance_id(monitor_tmp) == b.instance_id
    assert [c for c in all_calls() if c[0] == "loadScript"] == [
        ("loadScript", monitor_tmp, monitor_plugin)
    ]
    assert any(c[0] == "start" for c in all_calls())
    # The stale script of the previous instance survives start().
    assert stale.exists()

    # -- activate: one-shot written, tagged, loaded and run ------------ #
    assert b.activate("{w-1}") is True
    oneshot_tmp = b._oneshot_tmp
    assert read_script_instance_id(oneshot_tmp) == b.instance_id
    assert (
        "loadScript",
        oneshot_tmp,
        b.plugin_name("linxdock_activate"),
    ) in all_calls()
    assert len([c for c in all_calls() if c[0] == "start"]) == 2
    # The file must outlive run() while KWin reads it asynchronously.
    assert os.path.exists(oneshot_tmp)

    # -- OneShotDone: the one-shot is unloaded immediately ------------- #
    b._on_oneshot_done(f"{b.instance_id}:{b._oneshot_gen}")
    assert (
        "unloadScript",
        b.plugin_name("linxdock_activate"),
    ) in all_calls()
    assert not os.path.exists(oneshot_tmp)
    assert b._oneshot_tmp is None

    # -- a second one-shot is still loaded when stop() arrives --------- #
    assert b.activate("{w-2}") is True
    gen2_tmp = b._oneshot_tmp
    assert os.path.exists(gen2_tmp)

    # -- scripts owned by another instance are never unloaded ---------- #
    assert (
        b._unload_script(b.plugin_name("linxdock_activate"), str(stale)) == "deadbeef"
    )
    assert "linxdock_activate_deadbeef" not in [
        c[1] for c in all_calls() if c[0] == "unloadScript"
    ]

    # -- stop: own scripts unloaded, D-Bus torn down, files removed ---- #
    b.stop()
    unload_plugins = [c[1] for c in all_calls() if c[0] == "unloadScript"]
    assert monitor_plugin in unload_plugins
    assert b.plugin_name("linxdock_activate") in unload_plugins
    assert "linxdock_activate_deadbeef" not in unload_plugins
    assert not os.path.exists(monitor_tmp)
    assert not os.path.exists(gen2_tmp)
    # The foreign instance's file is left for its owner to manage.
    assert stale.exists()
    bus.unregisterObject.assert_called_once_with(_PATH)
    bus.unregisterService.assert_called_once_with(_SERVICE)
    assert b._registered is False

    # -- stop is idempotent -------------------------------------------- #
    total_calls = len(all_calls())
    obj_calls = bus.unregisterObject.call_count
    svc_calls = bus.unregisterService.call_count
    b.stop()  # must not raise
    new_calls = all_calls()  # unloadScript replays are harmless (KWin
    # ignores unknown plugin names); no load/run churn is allowed though.
    assert not [c for c in new_calls[total_calls:] if c[0] in ("loadScript", "start")]
    assert "linxdock_activate_deadbeef" not in [
        c[1] for c in new_calls if c[0] == "unloadScript"
    ]
    assert bus.unregisterObject.call_count == obj_calls
    assert bus.unregisterService.call_count == svc_calls
    assert b._registered is False


# --- error handling --------------------------------------------------- #


def test_load_script_error_reply_returns_minus_one(tmp_path, monkeypatch):
    """An ErrorMessage reply from loadScript yields -1."""
    b, _bus = _make_backend(tmp_path, monkeypatch, instance_id="err01")
    iface = Mock()
    iface.call.return_value = _error_reply("no such file")
    b._scripting_iface = Mock(return_value=iface)

    assert b._load_script("/tmp/x.js", "plugin") == -1


def test_load_script_success_returns_script_id(tmp_path, monkeypatch):
    """A normal reply yields the script id KWin assigned."""
    reply = Mock()
    reply.type.return_value = "ReplyMessage"  # != ErrorMessage
    reply.arguments.return_value = [42]
    b, _bus = _make_backend(tmp_path, monkeypatch, instance_id="err02")
    iface = Mock()
    iface.call.return_value = reply
    b._scripting_iface = Mock(return_value=iface)

    assert b._load_script("/tmp/x.js", "plugin") == 42


def test_load_script_empty_arguments_returns_minus_one(tmp_path, monkeypatch):
    """An argument-less (successful) reply yields -1."""
    reply = Mock()
    reply.type.return_value = "ReplyMessage"
    reply.arguments.return_value = []
    b, _bus = _make_backend(tmp_path, monkeypatch, instance_id="err03")
    iface = Mock()
    iface.call.return_value = reply
    b._scripting_iface = Mock(return_value=iface)

    assert b._load_script("/tmp/x.js", "plugin") == -1


def test_run_script_survives_error_reply(tmp_path, monkeypatch):
    """An ErrorMessage from /Scripting start is logged, not raised."""
    b, _bus = _make_backend(tmp_path, monkeypatch, instance_id="err04")
    iface = Mock()
    iface.call.return_value = _error_reply("start failed")
    b._scripting_iface = Mock(return_value=iface)

    b._run_script(3)  # must not raise


def test_window_control_survives_write_failure(tmp_path, monkeypatch):
    """An OSError while writing the script file yields False."""
    b, _bus = _make_backend(tmp_path, monkeypatch, instance_id="err05")
    b._write_tmp = Mock(side_effect=OSError("no space left on device"))
    b._unload_script = Mock()
    b._remove_file = Mock()

    assert b.activate("{w}") is False
    assert b.minimize("{w}") is False
    assert b.close("{w}") is False


def test_on_raw_invalid_json_is_logged_not_raised(tmp_path, monkeypatch):
    """Malformed JSON from KWin never propagates out of the slot."""
    b, _bus = _make_backend(tmp_path, monkeypatch, instance_id="raw01")
    b._on_raw("this is not json {")  # must not raise
    b._on_raw("[{")  # partial decode also swallowed


def test_on_raw_emits_matched_windows(tmp_path, monkeypatch):
    """Valid snapshots emit windows_changed with matched desktop paths."""
    import json as json_mod

    b, _bus = _make_backend(tmp_path, monkeypatch, instance_id="raw02")
    emitted = []
    b.windows_changed.connect(emitted.append)
    b._index.match = Mock(
        side_effect=lambda desktop, cls, name: (
            "/usr/share/applications/foo.desktop" if desktop == "foo.desktop" else None
        )
    )

    payload = [
        {
            "id": "{w1}",
            "cls": "foo",
            "name": "foo",
            "desktop": "foo.desktop",
            "caption": "Foo",
            "minimized": False,
            "active": True,
        },
        {
            "id": "{w2}",
            "cls": "bar",
            "name": "bar",
            "desktop": "",
            "caption": "Unmatched",
            "minimized": True,
            "active": False,
        },
    ]
    b._on_raw(json_mod.dumps(payload))

    assert emitted == [{"/usr/share/applications/foo.desktop": [("{w1}", "Foo")]}]
    assert b._active_window == "{w1}"
    assert b.get_active_window() == "{w1}"


# ------------------------------------------------------------------ #
# Task 4.2.3: test_activate_window expanded — mock D-Bus layer
# ------------------------------------------------------------------ #


def _ok_reply(script_id=17):
    reply = Mock()
    reply.type.return_value = "ReplyMessage"  # != ErrorMessage
    reply.arguments.return_value = [script_id]
    return reply


def _install_fake_scripting_iface(monkeypatch, reply=None, capture=None):
    """Replace kwin_backend.QDBusInterface with a recording fake.

    Every _scripting_iface() call constructs a fake whose ctor args
    (service, path, interface, connection) and .call() invocations are
    recorded in `capture['ifaces']` / each iface's `.calls` list.
    """
    import linxdock.kwin_backend as kb

    if reply is None:
        reply = _ok_reply()
    if capture is None:
        capture = {"ifaces": []}

    class _FakeIface:
        def __init__(self, service, path, interface, conn):
            self.ctor = (service, path, interface, conn)
            self.calls = []
            capture["ifaces"].append(self)

        def call(self, *args):
            self.calls.append(args)
            if isinstance(reply, list):
                return reply[len(self.calls) - 1]
            return reply

    monkeypatch.setattr(kb, "QDBusInterface", _FakeIface)
    return capture


def test_activate_window_full_dbus_flow(tmp_path, monkeypatch):
    """activate() talks to org.kde.KWin /Scripting with the right
    service/path/interface, loads a tagged one-shot under the
    instance-scoped plugin name, starts it, and succeeds."""
    import json as json_mod

    from linxdock.kwin_backend import (
        _KWIN_SCRIPTING_IFACE,
        _KWIN_SCRIPTING_PATH,
        _KWIN_SERVICE,
    )

    b, bus = _make_backend(tmp_path, monkeypatch, instance_id="actdb1")
    capture = _install_fake_scripting_iface(monkeypatch)

    window_id = "{11111111-2222-3333-4444-555555555555}"
    assert b.activate(window_id) is True

    # The /Scripting interface is constructed against KWin's service on
    # the session bus.
    assert capture["ifaces"], "no QDBusInterface was constructed"
    service, path, interface, conn = capture["ifaces"][0].ctor
    assert service == _KWIN_SERVICE
    assert path == _KWIN_SCRIPTING_PATH
    assert interface == _KWIN_SCRIPTING_IFACE
    assert conn is bus

    all_calls = [c for i in capture["ifaces"] for c in i.calls]

    # loadScript(path, plugin) with the instance-scoped plugin name.
    loads = [c for c in all_calls if c[0] == "loadScript"]
    assert len(loads) == 1
    script_path, plugin = loads[0][1], loads[0][2]
    assert plugin == b.plugin_name("linxdock_activate")
    assert script_path == b._oneshot_tmp
    assert script_path.endswith("_winctl.js")

    # The script file on disk carries the window id and our UUID tag.
    from linxdock.kwin_backend import parse_script_uuid, read_script_instance_id

    assert os.path.exists(script_path)
    with open(script_path, encoding="utf-8") as f:
        content = f.read()
    assert json_mod.dumps(window_id) in content
    assert read_script_instance_id(script_path) == b.instance_id
    assert parse_script_uuid(content) == b.instance_id

    # /Scripting start is the proven execution path.
    assert any(c[0] == "start" for c in all_calls)


def test_activate_window_dbus_error_reply(tmp_path, monkeypatch):
    """An ErrorMessage from loadScript makes activate() return False
    without ever calling /Scripting start; nothing crashes."""
    b, _bus = _make_backend(tmp_path, monkeypatch, instance_id="actdb2")
    capture = _install_fake_scripting_iface(
        monkeypatch, reply=_error_reply("KWin is gone")
    )

    assert b.activate("{win-err}") is False
    all_calls = [c for i in capture["ifaces"] for c in i.calls]
    assert not [c for c in all_calls if c[0] == "start"]
    # The failed script file is still tracked for later cleanup.
    assert b._oneshot_tmp is not None


def test_activate_window_start_error_is_non_fatal(tmp_path, monkeypatch):
    """An ErrorMessage from /Scripting start is logged only; activate()
    still reports success because the script was loaded."""
    b, _bus = _make_backend(tmp_path, monkeypatch, instance_id="actdb3")
    ok = _ok_reply(31)
    capture = _install_fake_scripting_iface(
        monkeypatch, reply=[ok, _error_reply("start denied")]
    )

    assert b.activate("{win-st}") is True
    all_calls = [c for i in capture["ifaces"] for c in i.calls]
    assert any(c[0] == "start" for c in all_calls)


def test_activate_window_none_and_empty_ids_do_not_crash(tmp_path, monkeypatch):
    """Missing/invalid window ids: no exception, a script is still built
    (it simply matches no window), and the call returns True."""
    b, _bus = _make_backend(tmp_path, monkeypatch, instance_id="actdb4")
    capture = _install_fake_scripting_iface(monkeypatch)

    assert b.activate(None) is True
    assert b.activate("") is True

    loads = [c for i in capture["ifaces"] for c in i.calls if c[0] == "loadScript"]
    assert len(loads) == 2
    # Each new one-shot removes the previous one; the last file survives.
    assert not os.path.exists(loads[0][1])
    assert os.path.exists(loads[1][1])


def test_minimize_and_close_use_same_dbus_mechanism(tmp_path, monkeypatch):
    """minimize()/close() ride the same one-shot /Scripting flow."""
    b, _bus = _make_backend(tmp_path, monkeypatch, instance_id="actdb5")
    capture = _install_fake_scripting_iface(monkeypatch)

    assert b.minimize("{w-min}") is True
    assert b.close("{w-close}") is True

    all_calls = [c for i in capture["ifaces"] for c in i.calls]
    assert len([c for c in all_calls if c[0] == "loadScript"]) == 2
    assert len([c for c in all_calls if c[0] == "start"]) == 2


def _raise_with_callback(tmp_path, monkeypatch, instance_id):
    b, _bus = _make_backend(tmp_path, monkeypatch, instance_id=instance_id)
    b._remove_file = Mock()
    b._unload_script = Mock()
    b._load_script = Mock(return_value=12)
    b._run_script = Mock()
    b._write_tmp = Mock(return_value=str(tmp_path / "o_winctl.js"))
    cb = Mock()
    assert b.raise_window_for_folder("Docs", "org.kde.dolphin", on_not_found=cb)
    return b, cb, f"{instance_id}:{b._oneshot_gen}"


def test_raise_window_for_folder_notfound_calls_fallback(tmp_path, monkeypatch):
    b, cb, token = _raise_with_callback(tmp_path, monkeypatch, "rf0010")
    b._on_oneshot_done("notfound:" + token)
    cb.assert_called_once()


def test_raise_window_for_folder_found_skips_fallback(tmp_path, monkeypatch):
    b, cb, token = _raise_with_callback(tmp_path, monkeypatch, "rf0011")
    b._on_oneshot_done("found:" + token)
    b._finish_oneshot(b._oneshot_gen, None, token)  # safety-net timer later
    cb.assert_not_called()


def test_raise_window_for_folder_no_report_calls_fallback(tmp_path, monkeypatch):
    b, cb, token = _raise_with_callback(tmp_path, monkeypatch, "rf0012")
    b._finish_oneshot(b._oneshot_gen, None, token)
    cb.assert_called_once()
