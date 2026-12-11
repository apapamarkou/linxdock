"""Tests for desktop_entry module."""

import textwrap
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from linxdock.desktop_entry import (
    expand_field_codes,
    find_desktop_files,
    launch_desktop_file,
    parse_desktop_file,
)


@pytest.mark.skipif(
    not Path("/usr/share/applications/firefox.desktop").exists(),
    reason="Firefox not installed",
)
def test_parse_firefox_desktop():
    """Test parsing Firefox desktop file."""
    app = parse_desktop_file("/usr/share/applications/firefox.desktop")
    assert app is not None
    assert "Firefox" in app.name
    assert app.icon_name == "firefox"
    assert "firefox" in app.exec_cmd.lower()


def test_parse_nonexistent_file():
    """Test parsing non-existent file returns None."""
    app = parse_desktop_file("/nonexistent/path.desktop")
    assert app is None


def test_parse_konsole_desktop(tmp_path):
    """Test parsing a Konsole-like desktop file from a fixture."""
    konsole_desktop = textwrap.dedent("""\
        [Desktop Entry]
        Type=Application
        Name=Konsole
        Exec=konsole
        Icon=utilities-terminal
        Terminal=false
    """)
    desktop_path = tmp_path / "org.kde.konsole.desktop"
    desktop_path.write_text(konsole_desktop)

    app = parse_desktop_file(str(desktop_path))
    assert app is not None
    assert "Konsole" in app.name
    assert app.icon_name is not None


def test_find_desktop_files(tmp_path):
    """Test finding desktop files in a custom directory."""
    # Create a few fixture .desktop files
    firefox_desktop = textwrap.dedent("""\
        [Desktop Entry]
        Type=Application
        Name=Firefox
        Exec=firefox
        Icon=firefox
    """)
    vscode_desktop = textwrap.dedent("""\
        [Desktop Entry]
        Type=Application
        Name=Visual Studio Code
        Exec=code
        Icon=code
    """)
    (tmp_path / "firefox.desktop").write_text(firefox_desktop)
    (tmp_path / "code.desktop").write_text(vscode_desktop)

    files = find_desktop_files([str(tmp_path)])
    assert isinstance(files, list)
    assert len(files) == 2
    # Check that firefox is in the list
    assert any("firefox.desktop" in f for f in files)
    assert any("code.desktop" in f for f in files)


def test_find_desktop_files_custom_dir():
    """Test finding desktop files in custom directory."""
    files = find_desktop_files(["/usr/share/applications"])
    assert isinstance(files, list)
    assert len(files) > 0
    # All files should be in the specified directory
    for f in files:
        assert f.startswith("/usr/share/applications/")


# ---------------------------------------------------------------------------
# expand_field_codes tests  (task 1.3.7)
# No real file I/O or GIO calls needed – exercise the function directly.
# ---------------------------------------------------------------------------

DESKTOP = "/apps/myapp.desktop"
NAME = "My App"
ICON = "my-icon"


class TestExpandFieldCodeSingleFile:
    """%f → first file from the list."""

    def test_single_file_substituted(self):
        args = expand_field_codes("app %f", DESKTOP, NAME, ICON, ["/home/user/doc.txt"])
        assert "/home/user/doc.txt" in args

    def test_single_file_no_files_gives_empty(self):
        # With no files the placeholder is replaced by an empty string,
        # which shlex.split strips – so the token simply disappears.
        args = expand_field_codes("app %f", DESKTOP, NAME, ICON, [])
        assert "/home/user/doc.txt" not in args
        assert "app" in args

    def test_single_file_only_first_used(self):
        args = expand_field_codes("app %f", DESKTOP, NAME, ICON, ["/a.txt", "/b.txt"])
        assert "/a.txt" in args
        assert "/b.txt" not in args


class TestExpandFieldCodeMultipleFiles:
    """%F → all files from the list."""

    def test_multiple_files_all_present(self):
        args = expand_field_codes("app %F", DESKTOP, NAME, ICON, ["/a.txt", "/b.txt"])
        assert "/a.txt" in args
        assert "/b.txt" in args

    def test_multiple_files_no_files_gives_no_paths(self):
        args = expand_field_codes("app %F", DESKTOP, NAME, ICON, [])
        assert "app" in args
        # No stray path tokens
        assert not any(a.startswith("/") for a in args)


class TestExpandFieldCodeSingleURL:
    """%u → first URL from the list."""

    def test_single_url_substituted(self):
        args = expand_field_codes(
            "browser --url=%u", DESKTOP, NAME, ICON, ["https://example.com"]
        )
        joined = " ".join(args)
        assert "https://example.com" in joined

    def test_single_url_embedded_in_flag(self):
        # --url=%u should become --url=https://... as a single token
        args = expand_field_codes(
            "browser --url=%u", DESKTOP, NAME, ICON, ["https://example.com"]
        )
        assert "--url=https://example.com" in args

    def test_single_url_no_files_becomes_empty(self):
        args = expand_field_codes("browser %u", DESKTOP, NAME, ICON, [])
        assert "browser" in args
        assert not any("http" in a for a in args)


class TestExpandFieldCodeMultipleURLs:
    """%U → all URLs from the list."""

    def test_multiple_urls_all_present(self):
        urls = ["https://a.com", "https://b.com"]
        args = expand_field_codes("browser %U", DESKTOP, NAME, ICON, urls)
        assert "https://a.com" in args
        assert "https://b.com" in args

    def test_multiple_urls_no_files_cleans_up(self):
        args = expand_field_codes("browser %U", DESKTOP, NAME, ICON, [])
        assert "browser" in args
        assert not any("http" in a for a in args)


class TestExpandFieldCodeLiteralPercent:
    """%%  → literal %."""

    def test_double_percent_becomes_literal(self):
        args = expand_field_codes("app --percent=%%", DESKTOP, NAME, ICON, [])
        assert "--percent=%" in args

    def test_double_percent_not_treated_as_code(self):
        # %%f should become %f, not expand as a file field code
        args = expand_field_codes("app %%f", DESKTOP, NAME, ICON, ["/ignored.txt"])
        assert "%f" in " ".join(args)
        assert "/ignored.txt" not in args


class TestExpandFieldCodeIcon:
    """%i → --icon <IconName>."""

    def test_icon_flag_inserted(self):
        args = expand_field_codes("app %i", DESKTOP, NAME, ICON, [])
        assert "--icon" in args
        assert ICON in args

    def test_icon_empty_when_no_icon(self):
        args = expand_field_codes("app %i", DESKTOP, NAME, "", [])
        assert "--icon" not in args


class TestExpandFieldCodeAppName:
    """%c → translated application name."""

    def test_app_name_substituted(self):
        # %c is replaced inline; shlex.split then tokenises the result, so
        # "My App" becomes two tokens.  Verify both words appear.
        args = expand_field_codes("app --name=%c", DESKTOP, NAME, ICON, [])
        joined = " ".join(args)
        assert NAME in joined

    def test_app_name_no_code_in_output(self):
        args = expand_field_codes("app %c", DESKTOP, NAME, ICON, [])
        joined = " ".join(args)
        assert "%c" not in joined
        assert NAME in joined


class TestExpandFieldCodeDesktopFilePath:
    """%k → desktop file location."""

    def test_desktop_path_substituted(self):
        args = expand_field_codes("app --desktop=%k", DESKTOP, NAME, ICON, [])
        assert f"--desktop={DESKTOP}" in args


class TestExpandDeprecatedFieldCodes:
    """%d %D %n %N %v are silently removed."""

    @pytest.mark.parametrize("code", ["%d", "%D", "%n", "%N", "%v"])
    def test_deprecated_code_removed(self, code):
        args = expand_field_codes(f"app {code}", DESKTOP, NAME, ICON, [])
        assert code not in " ".join(args)
        assert "app" in args

    def test_multiple_deprecated_codes_all_removed(self):
        args = expand_field_codes("app %d %D %n %N %v", DESKTOP, NAME, ICON, [])
        joined = " ".join(args)
        for code in ["%d", "%D", "%n", "%N", "%v"]:
            assert code not in joined


class TestExpandFieldCodeEmbedded:
    """Field codes embedded inside longer argument strings."""

    def test_url_embedded_no_space(self):
        args = expand_field_codes(
            "browser --open-url=%u", DESKTOP, NAME, ICON, ["https://x.com"]
        )
        assert "--open-url=https://x.com" in args

    def test_file_in_quotes(self):
        # Desktop spec allows quoted %f; shlex handles the quoting.
        args = expand_field_codes(
            'app "%f"', DESKTOP, NAME, ICON, ["/path/to/file.txt"]
        )
        assert "/path/to/file.txt" in args

    def test_icon_mid_command(self):
        args = expand_field_codes("app --opt1 %i --opt2", DESKTOP, NAME, ICON, [])
        assert "--icon" in args
        assert ICON in args
        assert "--opt1" in args
        assert "--opt2" in args


class TestExpandFieldCodeNoFiles:
    """When no files are supplied, file/URL codes produce clean output."""

    def test_no_files_f_code_removed(self):
        args = expand_field_codes("app %f", DESKTOP, NAME, ICON, None)
        assert "app" in args
        assert len([a for a in args if a.startswith("/")]) == 0

    def test_no_files_u_code_removed(self):
        args = expand_field_codes("app %u", DESKTOP, NAME, ICON, None)
        assert "app" in args

    def test_no_files_F_code_removed(self):
        args = expand_field_codes("app %F extra", DESKTOP, NAME, ICON, None)
        assert "app" in args
        assert "extra" in args

    def test_no_files_U_code_removed(self):
        args = expand_field_codes("app %U extra", DESKTOP, NAME, ICON, None)
        assert "app" in args
        assert "extra" in args


class TestExpandFieldCodeReturnType:
    """Return value is always a list of strings."""

    def test_returns_list(self):
        result = expand_field_codes("app", DESKTOP, NAME, ICON, [])
        assert isinstance(result, list)
        assert all(isinstance(a, str) for a in result)

    def test_empty_exec_returns_empty_list(self):
        result = expand_field_codes("", DESKTOP, NAME, ICON, [])
        assert result == []


class TestExpandFieldCodeQuotingFixes:
    """Tests for the quoting fix (tokenize-first approach)."""

    def test_single_file_with_spaces(self):
        args = expand_field_codes("app %f", DESKTOP, NAME, ICON, ["/tmp/my file.txt"])
        assert args == ["app", "/tmp/my file.txt"]

    def test_single_file_with_quotes_in_name(self):
        args = expand_field_codes("app %f", DESKTOP, NAME, ICON, ["/tmp/it's.txt"])
        assert args == ["app", "/tmp/it's.txt"]

    def test_multiple_files_with_spaces_preserved(self):
        args = expand_field_codes(
            "app %F", DESKTOP, NAME, ICON, ["/a.txt", "/my file.txt"]
        )
        assert args == ["app", "/a.txt", "/my file.txt"]

    def test_app_name_as_own_token(self):
        args = expand_field_codes("app %c", DESKTOP, NAME, ICON, [])
        assert args == ["app", "My App"]

    def test_app_name_embedded_in_flag(self):
        args = expand_field_codes("app --name=%c", DESKTOP, NAME, ICON, [])
        assert args == ["app", "--name=My App"]

    def test_file_with_double_spaces_preserved(self):
        args = expand_field_codes("app %f", DESKTOP, NAME, ICON, ["/tmp/a  b.txt"])
        assert args == ["app", "/tmp/a  b.txt"]

    def test_file_with_percent_c_not_rewritten(self):
        args = expand_field_codes("app %f", DESKTOP, NAME, ICON, ["/tmp/100%c.txt"])
        assert args == ["app", "/tmp/100%c.txt"]

    def test_double_percent_becomes_literal(self):
        args = expand_field_codes("app %%", DESKTOP, NAME, ICON, [])
        assert args == ["app", "%"]

    def test_no_files_and_F_produces_no_extra_args(self):
        args = expand_field_codes("app %F", DESKTOP, NAME, ICON, [])
        assert args == ["app"]


# ---------------------------------------------------------------------------
# Integration test: Terminal=true handling (task 1.3.8)
# ---------------------------------------------------------------------------


def _write_terminal_desktop(tmp_path: Path, terminal: bool) -> str:
    """Write a minimal .desktop file and return its path."""
    content = textwrap.dedent(f"""\
        [Desktop Entry]
        Type=Application
        Name=TestApp
        Exec=echo hello
        Icon=utilities-terminal
        Terminal={'true' if terminal else 'false'}
    """)
    p = tmp_path / "testapp.desktop"
    p.write_text(content)
    return str(p)


def _make_gio_mocks():
    """Return (mock_gio, mock_glib, mock_desktop_info) with sensible defaults."""
    mock_desktop_info = MagicMock()
    mock_desktop_info.launch.return_value = True
    mock_desktop_info.launch_uris_as_manager.return_value = True

    mock_gio = MagicMock()
    mock_gio.DesktopAppInfo.new_from_filename.return_value = mock_desktop_info
    mock_gio.AppLaunchContext.new.return_value = MagicMock()
    mock_gio.File.new_for_path.return_value = MagicMock()
    mock_gio.File.new_for_uri.return_value = MagicMock()

    # GLib.Error must be a real exception class so except-clauses work.
    mock_glib = MagicMock()
    mock_glib.Error = OSError

    return mock_gio, mock_glib, mock_desktop_info


class TestTerminalTrueLaunchesViaGIO:
    """When Terminal=true, launch_desktop_file must use GIO's desktop_file.launch().

    GIO reads Terminal= internally and wraps the command in the configured
    terminal emulator before spawning the process.  Our code must call
    ``Gio.DesktopAppInfo.new_from_filename`` then ``.launch()`` — it must NOT
    inspect or handle Terminal= itself.
    """

    def test_gio_new_from_filename_called_for_terminal_true(self, tmp_path):
        """launch_desktop_file calls DesktopAppInfo.new_from_filename() for Terminal=true apps."""
        desktop_path = _write_terminal_desktop(tmp_path, terminal=True)
        mock_gio, mock_glib, _mock_desktop_info = _make_gio_mocks()

        gi_mock = MagicMock()
        gi_mock.repository.Gio = mock_gio
        gi_mock.repository.GLib = mock_glib

        with patch.dict(
            "sys.modules",
            {
                "gi": gi_mock,
                "gi.repository": gi_mock.repository,
            },
        ):
            result = launch_desktop_file(desktop_path)

        assert result is True
        mock_gio.DesktopAppInfo.new_from_filename.assert_called_once_with(desktop_path)

    def test_gio_launch_called_for_terminal_true(self, tmp_path):
        """launch_desktop_file calls desktop_file.launch() for Terminal=true apps."""
        desktop_path = _write_terminal_desktop(tmp_path, terminal=True)
        mock_gio, mock_glib, _mock_desktop_info = _make_gio_mocks()

        gi_mock = MagicMock()
        gi_mock.repository.Gio = mock_gio
        gi_mock.repository.GLib = mock_glib

        with patch.dict(
            "sys.modules",
            {
                "gi": gi_mock,
                "gi.repository": gi_mock.repository,
            },
        ):
            result = launch_desktop_file(desktop_path)

        assert result is True
        _mock_desktop_info.launch_uris_as_manager.assert_called_once()

    def test_gio_launch_called_for_terminal_false(self, tmp_path):
        """launch_desktop_file uses the same GIO code path regardless of Terminal=."""
        desktop_path = _write_terminal_desktop(tmp_path, terminal=False)
        mock_gio, mock_glib, mock_desktop_info = _make_gio_mocks()

        gi_mock = MagicMock()
        gi_mock.repository.Gio = mock_gio
        gi_mock.repository.GLib = mock_glib

        with patch.dict(
            "sys.modules",
            {
                "gi": gi_mock,
                "gi.repository": gi_mock.repository,
            },
        ):
            result = launch_desktop_file(desktop_path)

        assert result is True
        mock_gio.DesktopAppInfo.new_from_filename.assert_called_once_with(desktop_path)
        mock_desktop_info.launch_uris_as_manager.assert_called_once()

    def test_no_subprocess_popen_for_terminal_true(self, tmp_path):
        """launch_desktop_file must NOT call subprocess.Popen when GIO succeeds."""
        desktop_path = _write_terminal_desktop(tmp_path, terminal=True)
        mock_gio, mock_glib, _mock_desktop_info = _make_gio_mocks()

        gi_mock = MagicMock()
        gi_mock.repository.Gio = mock_gio
        gi_mock.repository.GLib = mock_glib

        with (
            patch.dict(
                "sys.modules",
                {
                    "gi": gi_mock,
                    "gi.repository": gi_mock.repository,
                },
            ),
            patch("subprocess.Popen") as mock_popen,
        ):
            launch_desktop_file(desktop_path)
            mock_popen.assert_not_called()

    def test_gio_unavailable_returns_false(self, tmp_path):
        """launch_desktop_file returns False when GIO (PyGObject) is not available."""
        desktop_path = _write_terminal_desktop(tmp_path, terminal=True)

        with patch.dict("sys.modules", {"gi": None, "gi.repository": None}):
            result = launch_desktop_file(desktop_path)

        assert result is False


# ---------------------------------------------------------------------------
# Launch arguments: setsid child setup and systemd-run wrapping (task 5.2)
# ---------------------------------------------------------------------------


def _run_gio_launch(tmp_path, env, which, terminal=False, path=""):
    """Run launch_desktop_file with mocked GIO; return (mock_gio, desktop_info)."""
    desktop_path = _write_terminal_desktop(tmp_path, terminal=terminal)
    mock_gio, mock_glib, info = _make_gio_mocks()
    info.get_boolean.return_value = terminal
    info.get_string.return_value = path
    info.get_commandline.return_value = "echo hello"
    info.get_name.return_value = "TestApp"
    wrapped = MagicMock()
    wrapped.launch.return_value = True
    mock_gio.AppInfo.create_from_commandline.return_value = wrapped
    mock_gio.wrapped = wrapped

    gi_mock = MagicMock()
    gi_mock.repository.Gio = mock_gio
    gi_mock.repository.GLib = mock_glib
    clean = {"INVOCATION_ID": None, "SYSTEMD_EXEC_PID": None}
    with (
        patch.dict("sys.modules", {"gi": gi_mock, "gi.repository": gi_mock.repository}),
        patch.dict("os.environ", {k: v for k, v in env.items()}),
        patch("linxdock.desktop_entry.shutil.which", return_value=which),
    ):
        import os

        for k in clean:
            if k not in env:
                os.environ.pop(k, None)
        assert launch_desktop_file(desktop_path) is True
    return mock_gio, info


class TestLaunchArguments:
    def test_child_setup_setsid_passed_to_gio(self, tmp_path):
        from linxdock.desktop_entry import _child_setup_setsid

        mock_gio, info = _run_gio_launch(tmp_path, {}, None)
        args = info.launch_uris_as_manager.call_args.args
        assert args[3] is _child_setup_setsid

    def test_child_setup_calls_setsid_and_swallows_oserror(self):
        from linxdock.desktop_entry import _child_setup_setsid

        with patch("linxdock.desktop_entry.os.setsid") as m:
            _child_setup_setsid()
            m.assert_called_once_with()
        with patch("linxdock.desktop_entry.os.setsid", side_effect=OSError):
            _child_setup_setsid()

    def test_manual_launch_uses_start_new_session(self, tmp_path):
        from linxdock.desktop_entry import launch_desktop_file_manual

        desktop_path = _write_terminal_desktop(tmp_path, terminal=False)
        with patch("linxdock.desktop_entry.subprocess.Popen") as popen:
            assert launch_desktop_file_manual(desktop_path) is True
        assert popen.call_args.kwargs["start_new_session"] is True


class TestSystemdScopeWrapping:
    @pytest.mark.parametrize("var", ["INVOCATION_ID", "SYSTEMD_EXEC_PID"])
    def test_wrapped_when_systemd_env_and_systemd_run_present(self, tmp_path, var):
        mock_gio, info = _run_gio_launch(tmp_path, {var: "1"}, "/usr/bin/systemd-run")
        cmd = mock_gio.AppInfo.create_from_commandline.call_args.args[0]
        assert cmd.startswith("systemd-run --user --scope")
        mock_gio.wrapped.launch.assert_called_once()
        info.launch_uris_as_manager.assert_not_called()

    def test_not_wrapped_without_systemd_env(self, tmp_path):
        mock_gio, info = _run_gio_launch(tmp_path, {}, "/usr/bin/systemd-run")
        mock_gio.AppInfo.create_from_commandline.assert_not_called()
        info.launch_uris_as_manager.assert_called_once()

    def test_not_wrapped_without_systemd_run(self, tmp_path):
        mock_gio, info = _run_gio_launch(tmp_path, {"INVOCATION_ID": "1"}, None)
        mock_gio.AppInfo.create_from_commandline.assert_not_called()
        info.launch_uris_as_manager.assert_called_once()

    def test_not_wrapped_for_terminal_true(self, tmp_path):
        mock_gio, info = _run_gio_launch(
            tmp_path, {"INVOCATION_ID": "1"}, "/usr/bin/systemd-run", terminal=True
        )
        mock_gio.AppInfo.create_from_commandline.assert_not_called()
        info.launch_uris_as_manager.assert_called_once()

    def test_not_wrapped_when_path_set(self, tmp_path):
        mock_gio, info = _run_gio_launch(
            tmp_path, {"INVOCATION_ID": "1"}, "/usr/bin/systemd-run", path="/tmp"
        )
        mock_gio.AppInfo.create_from_commandline.assert_not_called()
        info.launch_uris_as_manager.assert_called_once()
