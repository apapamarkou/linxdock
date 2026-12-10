"""Tests for KWinBackend."""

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
