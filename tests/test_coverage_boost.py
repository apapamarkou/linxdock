"""Additional tests to boost code coverage across pure-logic modules.

Targets:
- animations.compute_zoom_scale (pure math)
- dock_bar_layout: compute_layout, compute_layout_vertical, panel_left, slot_width, SeparatorIcon
- dock_bar_state: RunningAppsState helper methods
- folder_scanner: _recent_files, drop_files_into_folder, _open_path
- desktop_entry: launch_desktop_file_manual, DesktopIndex edge cases
- config: _clamp, _validate_string_list, _validate_dict_of_string_lists,
          _validate_dict_of_strings, _is_hex_color, _migrate_legacy_keys,
          multi_monitor validation, get_config_path, get_default_config
- __init__: fallback version path
- icon_theme: get_icon, get_fallback_icon
"""

import os
import textwrap
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


# ---------------------------------------------------------------------------
# animations.compute_zoom_scale
# ---------------------------------------------------------------------------


class TestComputeZoomScale:
    from linxdock.animations import compute_zoom_scale

    def test_at_zero_distance_returns_max_scale(self):
        from linxdock.animations import compute_zoom_scale

        scale = compute_zoom_scale(100, 100, 1.5, 3, 6, 48)
        assert scale == pytest.approx(1.5, rel=1e-3)

    def test_far_away_approaches_1(self):
        from linxdock.animations import compute_zoom_scale

        scale = compute_zoom_scale(0, 10000, 1.5, 3, 6, 48)
        assert scale == pytest.approx(1.0, abs=1e-6)

    def test_scale_between_1_and_zoom_factor(self):
        from linxdock.animations import compute_zoom_scale

        scale = compute_zoom_scale(50, 100, 1.5, 3, 6, 48)
        assert 1.0 <= scale <= 1.5

    def test_symmetric_around_icon(self):
        from linxdock.animations import compute_zoom_scale

        left = compute_zoom_scale(50, 100, 1.5, 3, 6, 48)
        right = compute_zoom_scale(150, 100, 1.5, 3, 6, 48)
        assert left == pytest.approx(right, rel=1e-9)

    def test_zero_range_sigma_zero_returns_1(self):
        from linxdock.animations import compute_zoom_scale

        # zoom_range=0 → effective_range=0 → sigma=0 → returns 1.0
        scale = compute_zoom_scale(100, 100, 1.5, 0, 6, 48)
        assert scale == 1.0

    def test_larger_zoom_factor_gives_larger_peak(self):
        from linxdock.animations import compute_zoom_scale

        s1 = compute_zoom_scale(100, 100, 1.3, 3, 6, 48)
        s2 = compute_zoom_scale(100, 100, 1.7, 3, 6, 48)
        assert s2 > s1


# ---------------------------------------------------------------------------
# dock_bar_layout
# ---------------------------------------------------------------------------


class TestSlotWidth:
    def test_separator_returns_separator_width(self):
        from linxdock.dock_bar_layout import SEPARATOR_WIDTH, SeparatorIcon, slot_width

        sep = SeparatorIcon()
        assert slot_width(sep, 48) == SEPARATOR_WIDTH

    def test_non_separator_returns_base_size(self):
        from linxdock.dock_bar_layout import slot_width

        obj = object()
        assert slot_width(obj, 56) == 56


class TestPanelLeft:
    def test_centred(self):
        from linxdock.dock_bar_layout import panel_left

        assert panel_left(100, 300) == 100

    def test_panel_wider_than_widget(self):
        from linxdock.dock_bar_layout import panel_left

        # Result can be negative
        assert panel_left(400, 300) == -50

    def test_panel_equals_widget(self):
        from linxdock.dock_bar_layout import panel_left

        assert panel_left(300, 300) == 0


class TestComputeLayout:
    """Tests for the pure-logic compute_layout / compute_layout_vertical functions."""

    def _make_icon(self, desktop_path: str):
        """Return a minimal stub that looks like an AppIcon."""
        icon = MagicMock()
        icon.app_entry = MagicMock()
        icon.app_entry.desktop_path = desktop_path
        return icon

    def test_empty_slots_returns_sensible_panel(self):
        from linxdock.dock_bar_layout import compute_layout

        _, centers, _gs, _gps, _rsm = compute_layout(
            [], [], 48, 6, 8, -1, 0.0, 0.0, -1, 0.0, None, []
        )
        assert centers == []

    def test_single_icon_has_one_center(self):
        from linxdock.dock_bar_layout import compute_layout

        icon = self._make_icon("/apps/a.desktop")
        _, centers, _gs, _gps, _rsm = compute_layout(
            [icon], [1.0], 48, 6, 8, -1, 0.0, 0.0, -1, 0.0, None, [icon]
        )
        assert len(centers) == 1
        assert centers[0] > 0

    def test_two_icons_centers_increase(self):
        from linxdock.dock_bar_layout import compute_layout

        icons = [self._make_icon(f"/apps/{i}.desktop") for i in range(2)]
        _, centers, *_ = compute_layout(
            icons, [1.0, 1.0], 48, 6, 8, -1, 0.0, 0.0, -1, 0.0, None, icons
        )
        assert len(centers) == 2
        assert centers[1] > centers[0]

    def test_dragged_icon_excluded(self):
        from linxdock.dock_bar_layout import compute_layout

        icons = [self._make_icon(f"/apps/{i}.desktop") for i in range(3)]
        # Drag the second icon
        _, centers_drag, *_ = compute_layout(
            icons,
            [1.0, 1.0, 1.0],
            48,
            6,
            8,
            -1,
            0.0,
            0.0,
            -1,
            0.0,
            "/apps/1.desktop",
            icons,
        )
        _, centers_no_drag, *_ = compute_layout(
            icons, [1.0, 1.0, 1.0], 48, 6, 8, -1, 0.0, 0.0, -1, 0.0, None, icons
        )
        # With drag, one fewer slot computed
        assert len(centers_drag) == len(centers_no_drag) - 1

    def test_ghost_slot_injected(self):
        from linxdock.dock_bar_layout import compute_layout

        icons = [self._make_icon(f"/apps/{i}.desktop") for i in range(2)]
        # Drag icon 0, inject ghost at index 0 with width 48
        _panel_w, centers, gs, _gps, _rsm = compute_layout(
            icons, [1.0, 1.0], 48, 6, 8, 0, 48.0, 0.0, -1, 0.0, "/apps/0.desktop", icons
        )
        assert gs >= 0  # ghost slot was placed
        assert len(centers) == 2  # 1 real + 1 ghost

    def test_vertical_empty_slots(self):
        from linxdock.dock_bar_layout import compute_layout_vertical

        _, centers, _gs, _gps, _rsm = compute_layout_vertical(
            [], [], 48, 6, 8, -1, 0.0, -1, 0.0, None, []
        )
        assert centers == []

    def test_vertical_two_icons_centers_increase(self):
        from linxdock.dock_bar_layout import compute_layout_vertical

        icons = [self._make_icon(f"/apps/{i}.desktop") for i in range(2)]
        _, centers, *_ = compute_layout_vertical(
            icons, [1.0, 1.0], 48, 6, 8, -1, 0.0, -1, 0.0, None, icons
        )
        assert len(centers) == 2
        assert centers[1] > centers[0]

    def test_vertical_ghost_slot_injected(self):
        from linxdock.dock_bar_layout import compute_layout_vertical

        icons = [self._make_icon(f"/apps/{i}.desktop") for i in range(2)]
        _, _centers, gs, _gps, _rsm = compute_layout_vertical(
            icons, [1.0, 1.0], 48, 6, 8, 0, 48.0, -1, 0.0, "/apps/0.desktop", icons
        )
        assert gs >= 0

    def test_prev_ghost_slot_injected(self):
        from linxdock.dock_bar_layout import compute_layout

        icons = [self._make_icon(f"/apps/{i}.desktop") for i in range(3)]
        # Drag icon 0, ghost at 1, prev ghost at 0 (different from current)
        _panel_w, _centers, _gs, gps, _rsm = compute_layout(
            icons,
            [1.0, 1.0, 1.0],
            48,
            6,
            8,
            1,
            48.0,
            0.0,
            0,
            48.0,
            "/apps/0.desktop",
            icons,
        )
        assert gps >= 0


# ---------------------------------------------------------------------------
# dock_bar_state: helper methods
# ---------------------------------------------------------------------------


class TestRunningAppsStateHelpers:
    """Test the read-only helpers on RunningAppsState."""

    def _make_state(self):
        """Create a minimal RunningAppsState instance."""
        from linxdock.dock_bar_state import RunningAppsState

        class _Stub(RunningAppsState):
            def __init__(self):
                self._init_running_apps_state()

        return _Stub()

    def test_initial_snapshot_empty(self):
        state = self._make_state()
        assert state.get_last_running_snapshot() == {}

    def test_is_app_running_false_initially(self):
        state = self._make_state()
        assert state.is_app_running("/some/app.desktop") is False

    def test_get_window_ids_empty_initially(self):
        state = self._make_state()
        assert state.get_window_ids("/some/app.desktop") == []

    def test_snapshot_after_manual_set(self):
        state = self._make_state()
        state._last_running = {"/app.desktop": [(1, "Title")]}
        assert state.is_app_running("/app.desktop") is True
        assert state.get_window_ids("/app.desktop") == [1]

    def test_get_last_running_snapshot_returns_copy(self):
        state = self._make_state()
        state._last_running = {"/app.desktop": [(1, "T")]}
        snap = state.get_last_running_snapshot()
        snap["/other.desktop"] = []
        assert "/other.desktop" not in state._last_running


# ---------------------------------------------------------------------------
# folder_scanner
# ---------------------------------------------------------------------------


class TestRecentFiles:
    def test_nonexistent_dir_returns_empty(self):
        from linxdock.folder_scanner import _recent_files

        assert _recent_files("/nonexistent/path/xyz") == []

    def test_empty_dir_returns_empty(self, tmp_path):
        from linxdock.folder_scanner import _recent_files

        assert _recent_files(str(tmp_path)) == []

    def test_hidden_files_excluded(self, tmp_path):
        from linxdock.folder_scanner import _recent_files

        (tmp_path / ".hidden").write_text("x")
        (tmp_path / "visible.txt").write_text("x")
        result = _recent_files(str(tmp_path))
        names = [p.name for p in result]
        assert "visible.txt" in names
        assert ".hidden" not in names

    def test_directories_excluded(self, tmp_path):
        from linxdock.folder_scanner import _recent_files

        (tmp_path / "subdir").mkdir()
        (tmp_path / "file.txt").write_text("x")
        result = _recent_files(str(tmp_path))
        assert all(p.is_file() for p in result)

    def test_returns_at_most_n_files(self, tmp_path):
        from linxdock.folder_scanner import _recent_files

        for i in range(30):
            (tmp_path / f"file{i}.txt").write_text("x")
        result = _recent_files(str(tmp_path), n=10)
        assert len(result) == 10

    def test_newest_first(self, tmp_path):
        import time

        from linxdock.folder_scanner import _recent_files

        f1 = tmp_path / "old.txt"
        f1.write_text("x")
        time.sleep(0.01)
        f2 = tmp_path / "new.txt"
        f2.write_text("x")
        result = _recent_files(str(tmp_path))
        assert result[0].name == "new.txt"
        assert result[1].name == "old.txt"

    def test_path_is_file_returns_empty(self, tmp_path):
        from linxdock.folder_scanner import _recent_files

        f = tmp_path / "file.txt"
        f.write_text("x")
        # Pass a file path instead of dir
        assert _recent_files(str(f)) == []


class TestDropFilesIntoFolder:
    def test_copy_single_file(self, tmp_path):
        from linxdock.folder_scanner import drop_files_into_folder

        src = tmp_path / "src" / "file.txt"
        src.parent.mkdir()
        src.write_text("hello")
        dest = tmp_path / "dest"
        dest.mkdir()

        url = MagicMock()
        url.toLocalFile.return_value = str(src)

        result = drop_files_into_folder([url], str(dest))
        assert len(result) == 1
        assert (dest / "file.txt").read_text() == "hello"

    def test_name_collision_adds_suffix(self, tmp_path):
        from linxdock.folder_scanner import drop_files_into_folder

        src = tmp_path / "src" / "file.txt"
        src.parent.mkdir()
        src.write_text("new")
        dest = tmp_path / "dest"
        dest.mkdir()
        (dest / "file.txt").write_text("existing")

        url = MagicMock()
        url.toLocalFile.return_value = str(src)

        result = drop_files_into_folder([url], str(dest))
        assert len(result) == 1
        # Conflict resolved; original preserved
        assert (dest / "file.txt").read_text() == "existing"
        dest_path = Path(result[0])
        assert dest_path.name != "file.txt"
        assert dest_path.read_text() == "new"

    def test_empty_url_skipped(self, tmp_path):
        from linxdock.folder_scanner import drop_files_into_folder

        dest = tmp_path / "dest"
        dest.mkdir()
        url = MagicMock()
        url.toLocalFile.return_value = ""
        result = drop_files_into_folder([url], str(dest))
        assert result == []

    def test_move_removes_source(self, tmp_path):
        from linxdock.folder_scanner import drop_files_into_folder

        src = tmp_path / "src" / "file.txt"
        src.parent.mkdir()
        src.write_text("content")
        dest = tmp_path / "dest"
        dest.mkdir()

        url = MagicMock()
        url.toLocalFile.return_value = str(src)

        result = drop_files_into_folder([url], str(dest), move=True)
        assert len(result) == 1
        assert not src.exists()
        assert (dest / "file.txt").read_text() == "content"

    def test_copy_directory(self, tmp_path):
        from linxdock.folder_scanner import drop_files_into_folder

        src_dir = tmp_path / "src" / "mydir"
        src_dir.mkdir(parents=True)
        (src_dir / "inner.txt").write_text("inner")
        dest = tmp_path / "dest"
        dest.mkdir()

        url = MagicMock()
        url.toLocalFile.return_value = str(src_dir)

        result = drop_files_into_folder([url], str(dest))
        assert len(result) == 1
        assert (dest / "mydir" / "inner.txt").read_text() == "inner"


class TestOpenPath:
    def test_calls_xdg_open(self, tmp_path):
        from linxdock.folder_scanner import _open_path

        with patch("subprocess.Popen") as mock_popen:
            _open_path(str(tmp_path))
            mock_popen.assert_called_once_with(["xdg-open", str(tmp_path)])

    def test_oserror_logged(self):
        from linxdock.folder_scanner import _open_path

        with patch("subprocess.Popen", side_effect=OSError("not found")):
            # Should not raise
            _open_path("/some/path")


# ---------------------------------------------------------------------------
# desktop_entry.launch_desktop_file_manual
# ---------------------------------------------------------------------------


def _write_desktop(tmp_path, **kwargs):
    """Write a minimal .desktop file. kwargs override defaults."""
    defaults = {
        "Type": "Application",
        "Name": "TestApp",
        "Exec": "echo hello",
        "Icon": "test-icon",
        "Terminal": "false",
    }
    defaults.update(kwargs)
    lines = ["[Desktop Entry]"] + [f"{k}={v}" for k, v in defaults.items()]
    p = tmp_path / "test.desktop"
    p.write_text("\n".join(lines))
    return str(p)


class TestLaunchDesktopFileManual:
    def test_basic_launch(self, tmp_path):
        from linxdock.desktop_entry import launch_desktop_file_manual

        desktop = _write_desktop(tmp_path)
        with patch("subprocess.Popen") as mock_popen:
            result = launch_desktop_file_manual(desktop)
        assert result is True
        mock_popen.assert_called_once()

    def test_no_exec_returns_false(self, tmp_path):
        from linxdock.desktop_entry import launch_desktop_file_manual

        p = tmp_path / "noexec.desktop"
        p.write_text("[Desktop Entry]\nType=Application\nName=NoExec\n")
        result = launch_desktop_file_manual(str(p))
        assert result is False

    def test_nonexistent_file_returns_false(self):
        from linxdock.desktop_entry import launch_desktop_file_manual

        result = launch_desktop_file_manual("/nonexistent/path.desktop")
        assert result is False

    def test_terminal_true_wraps_in_terminal(self, tmp_path):
        import shutil

        from linxdock.desktop_entry import launch_desktop_file_manual

        desktop = _write_desktop(tmp_path, Terminal="true")
        # Find a terminal emulator on the system, or skip if none
        terminals = [
            "konsole",
            "gnome-terminal",
            "xterm",
            "xfce4-terminal",
            "alacritty",
        ]
        available = next((t for t in terminals if shutil.which(t)), None)
        if available is None:
            pytest.skip("No terminal emulator available")
        with patch("subprocess.Popen") as mock_popen:
            result = launch_desktop_file_manual(desktop)
        assert result is True
        args_used = mock_popen.call_args[0][0]
        assert available in args_used

    def test_terminal_true_no_terminal_emulator_returns_false(self, tmp_path):
        from linxdock.desktop_entry import launch_desktop_file_manual

        desktop = _write_desktop(tmp_path, Terminal="true")
        with patch("shutil.which", return_value=None):
            result = launch_desktop_file_manual(desktop)
        assert result is False

    def test_path_field_sets_cwd(self, tmp_path):
        from linxdock.desktop_entry import launch_desktop_file_manual

        desktop = _write_desktop(tmp_path, Path=str(tmp_path))
        captured = {}

        def fake_popen(args, cwd=None, **kwargs):
            captured["cwd"] = cwd
            return MagicMock()

        with patch("subprocess.Popen", side_effect=fake_popen):
            result = launch_desktop_file_manual(desktop)
        assert result is True
        assert captured["cwd"] == str(tmp_path)

    def test_oserror_on_popen_returns_false(self, tmp_path):
        from linxdock.desktop_entry import launch_desktop_file_manual

        desktop = _write_desktop(tmp_path)
        with patch("subprocess.Popen", side_effect=OSError("fail")):
            result = launch_desktop_file_manual(desktop)
        assert result is False

    def test_files_passed_via_percent_f(self, tmp_path):
        from linxdock.desktop_entry import launch_desktop_file_manual

        doc = tmp_path / "doc.txt"
        doc.write_text("x")
        desktop = _write_desktop(tmp_path, Exec="cat %f")
        captured = {}

        def fake_popen(args, **kwargs):
            captured["args"] = args
            return MagicMock()

        with patch("subprocess.Popen", side_effect=fake_popen):
            result = launch_desktop_file_manual(desktop, files=[str(doc)])
        assert result is True
        assert str(doc) in captured["args"]

    def test_non_desktop_entry_section_ignored(self, tmp_path):
        from linxdock.desktop_entry import launch_desktop_file_manual

        p = tmp_path / "multiaction.desktop"
        p.write_text(textwrap.dedent("""\
            [Desktop Entry]
            Type=Application
            Name=App
            Exec=echo hello
            [Desktop Action NewWindow]
            Exec=echo newwindow
        """))
        with patch("subprocess.Popen") as mock_popen:
            result = launch_desktop_file_manual(str(p))
        assert result is True
        args = mock_popen.call_args[0][0]
        assert "echo" in args
        assert "hello" in args


# ---------------------------------------------------------------------------
# config: uncovered branches
# ---------------------------------------------------------------------------


class TestClamp:
    def test_valid_in_range(self):
        from linxdock.config import _clamp

        assert _clamp(50, 0, 100, 48, "x", []) == 50

    def test_clamp_below_min(self):
        from linxdock.config import _clamp

        assert _clamp(-5, 0, 100, 48, "x", []) == 0

    def test_clamp_above_max(self):
        from linxdock.config import _clamp

        assert _clamp(200, 0, 100, 48, "x", []) == 100

    def test_invalid_type_uses_default(self):
        from linxdock.config import _clamp

        errors = []
        result = _clamp("bad", 0, 100, 48, "x", errors)
        assert result == 48
        assert errors

    def test_bool_treated_as_invalid(self):
        from linxdock.config import _clamp

        errors = []
        result = _clamp(True, 0, 100, 48, "x", errors)
        assert result == 48
        assert errors


class TestValidateStringList:
    def test_valid_list(self):
        from linxdock.config import _validate_string_list

        result = _validate_string_list(["a", "b"], "x", [])
        assert result == ["a", "b"]

    def test_not_a_list_returns_empty(self):
        from linxdock.config import _validate_string_list

        errors = []
        result = _validate_string_list("not a list", "x", errors)
        assert result == []
        assert errors

    def test_mixed_list_filters_non_strings(self):
        from linxdock.config import _validate_string_list

        errors = []
        result = _validate_string_list(["a", 1, None, "b"], "x", errors)
        assert result == ["a", "b"]
        assert len(errors) == 2


class TestValidateDictOfStringLists:
    def test_valid_dict(self):
        from linxdock.config import _validate_dict_of_string_lists

        result = _validate_dict_of_string_lists({"k": ["a", "b"]}, "x", [])
        assert result == {"k": ["a", "b"]}

    def test_non_dict_returns_empty(self):
        from linxdock.config import _validate_dict_of_string_lists

        errors = []
        result = _validate_dict_of_string_lists("bad", "x", errors)
        assert result == {}
        assert errors

    def test_non_string_key_skipped(self):
        from linxdock.config import _validate_dict_of_string_lists

        errors = []
        result = _validate_dict_of_string_lists({123: ["a"]}, "x", errors)
        assert result == {}
        assert errors

    def test_non_list_value_skipped(self):
        from linxdock.config import _validate_dict_of_string_lists

        errors = []
        result = _validate_dict_of_string_lists({"k": "bad"}, "x", errors)
        assert result == {}
        assert errors

    def test_mixed_items_in_list_filtered(self):
        from linxdock.config import _validate_dict_of_string_lists

        errors = []
        result = _validate_dict_of_string_lists({"k": ["a", 42]}, "x", errors)
        assert result == {"k": ["a"]}
        assert errors


class TestValidateDictOfStrings:
    def test_valid_dict(self):
        from linxdock.config import _validate_dict_of_strings

        result = _validate_dict_of_strings({"a": "b"}, "x", [])
        assert result == {"a": "b"}

    def test_non_dict_returns_empty(self):
        from linxdock.config import _validate_dict_of_strings

        errors = []
        result = _validate_dict_of_strings([], "x", errors)
        assert result == {}
        assert errors

    def test_non_string_key_skipped(self):
        from linxdock.config import _validate_dict_of_strings

        errors = []
        result = _validate_dict_of_strings({1: "v"}, "x", errors)
        assert result == {}
        assert errors

    def test_non_string_value_skipped(self):
        from linxdock.config import _validate_dict_of_strings

        errors = []
        result = _validate_dict_of_strings({"k": 42}, "x", errors)
        assert result == {}
        assert errors


class TestIsHexColor:
    def test_valid_hex(self):
        from linxdock.config import _is_hex_color

        assert _is_hex_color("#1e1e2e") is True
        assert _is_hex_color("#AABBCC") is True

    def test_invalid_hex_chars(self):
        from linxdock.config import _is_hex_color

        assert _is_hex_color("#gggggg") is False

    def test_wrong_length(self):
        from linxdock.config import _is_hex_color

        assert _is_hex_color("#fff") is False
        assert _is_hex_color("#1e1e2eff") is False

    def test_no_hash(self):
        from linxdock.config import _is_hex_color

        assert _is_hex_color("1e1e2e") is False

    def test_non_string(self):
        from linxdock.config import _is_hex_color

        assert _is_hex_color(None) is False
        assert _is_hex_color(123) is False


class TestMigrateIndicatorColor:
    def test_indicator_color_removed(self):
        from linxdock.config import _migrate_legacy_keys

        data = {"indicator_color": "#ff0000"}
        result = _migrate_legacy_keys(data)
        assert "indicator_color" not in result

    def test_existing_new_key_not_overwritten(self):
        from linxdock.config import _migrate_legacy_keys

        # If both zoom_scale and zoom_factor present, zoom_factor wins
        data = {"zoom_scale": 1.8, "zoom_factor": 1.5}
        result = _migrate_legacy_keys(data)
        assert result["zoom_factor"] == 1.5
        assert "zoom_scale" not in result


class TestValidateMultiMonitor:
    def test_invalid_multi_monitor_reset(self):
        from linxdock.config import DockConfig, validate_config

        config = DockConfig(multi_monitor="invalid")
        validated = validate_config(config)
        assert validated.multi_monitor == "all"

    def test_valid_primary_accepted(self):
        from linxdock.config import DockConfig, validate_config

        config = DockConfig(multi_monitor="primary")
        validated = validate_config(config)
        assert validated.multi_monitor == "primary"


class TestGetConfigPath:
    def test_returns_path_object(self):
        from linxdock.config import get_config_path

        p = get_config_path()
        assert isinstance(p, Path)
        assert p.name == "config.toml"

    def test_path_under_config_home(self):
        from linxdock.config import get_config_path

        p = get_config_path()
        assert "linxdock" in str(p)


class TestGetDefaultConfig:
    def test_returns_valid_config(self):
        from linxdock.config import get_default_config

        config = get_default_config()
        assert config.position == "bottom"
        assert config.icon_size == 48

    def test_pinned_apps_is_list(self):
        from linxdock.config import get_default_config

        config = get_default_config()
        assert isinstance(config.pinned_apps, list)


class TestLoadConfigTomlError:
    def test_invalid_toml_returns_default(self, tmp_path):
        from linxdock.config import load_config

        bad = tmp_path / "bad.toml"
        bad.write_text("not = valid toml ][")
        config = load_config(bad)
        assert config.position == "bottom"

    def test_type_error_returns_default(self, tmp_path):
        # icon_size should be int; passing a string trips a TypeError in DockConfig
        import tomli_w

        from linxdock.config import load_config

        bad = tmp_path / "bad_type.toml"
        with open(bad, "wb") as f:
            tomli_w.dump({"icon_size": "not_an_int"}, f)
        # DockConfig is a dataclass, no type enforcement, so validate_config handles it
        config = load_config(bad)
        # icon_size "not_an_int" hits _clamp's type check → default 48
        assert config.icon_size == 48


# ---------------------------------------------------------------------------
# __init__: fallback version path
# ---------------------------------------------------------------------------


class TestInitFallbackVersion:
    def test_fallback_version_string(self):
        """The fallback version constant exists and has the expected format."""
        import linxdock

        # _FALLBACK_VERSION is always defined regardless of install state
        assert linxdock._FALLBACK_VERSION == "0.1.0-dev"

    def test_version_attribute_is_string(self):
        """__version__ is always a string (either real or fallback)."""
        import linxdock

        assert isinstance(linxdock.__version__, str)
        assert len(linxdock.__version__) > 0


# ---------------------------------------------------------------------------
# icon_theme
# ---------------------------------------------------------------------------


class TestIconTheme:
    def test_get_fallback_icon_returns_qicon(self):
        from PyQt6.QtGui import QIcon
        from PyQt6.QtWidgets import QApplication

        from linxdock.icon_theme import get_fallback_icon

        QApplication.instance() or QApplication([])
        icon = get_fallback_icon()
        assert isinstance(icon, QIcon)

    def test_get_icon_with_path(self, tmp_path):
        from PyQt6.QtGui import QIcon, QPixmap
        from PyQt6.QtWidgets import QApplication

        from linxdock.icon_theme import get_icon

        QApplication.instance() or QApplication([])
        # Create a minimal 1x1 PNG icon file
        icon_path = tmp_path / "icon.png"
        pm = QPixmap(1, 1)
        pm.save(str(icon_path))
        icon = get_icon(str(icon_path))
        assert isinstance(icon, QIcon)

    def test_get_icon_nonexistent_uses_fallback(self):
        from PyQt6.QtGui import QIcon
        from PyQt6.QtWidgets import QApplication

        from linxdock.icon_theme import get_icon

        QApplication.instance() or QApplication([])
        icon = get_icon("definitely-does-not-exist-xyzzy-12345")
        assert isinstance(icon, QIcon)

    def test_get_icon_pixmaps_path(self, tmp_path):
        from PyQt6.QtGui import QPixmap
        from PyQt6.QtWidgets import QApplication

        from linxdock.icon_theme import get_icon

        QApplication.instance() or QApplication([])
        # Create a fake pixmaps file and patch the path check
        pm_path = tmp_path / "myicon.png"
        pm = QPixmap(1, 1)
        pm.save(str(pm_path))
        with patch("linxdock.icon_theme.Path") as mock_path_cls:
            # QIcon.fromTheme returns null, path doesn't start with /
            # We need to simulate the pixmaps path existing
            mock_instance = MagicMock()
            mock_instance.exists.return_value = True
            mock_instance.__str__ = MagicMock(return_value=str(pm_path))
            mock_path_cls.return_value = mock_instance
            with patch("linxdock.icon_theme.QIcon") as mock_qicon:
                mock_qicon.fromTheme.return_value = MagicMock(
                    isNull=MagicMock(return_value=True)
                )
                mock_qicon.return_value = MagicMock()
                get_icon("myicon")


# ---------------------------------------------------------------------------
# dock_bar_state: RunningAppsState.__init__ attributes
# ---------------------------------------------------------------------------


class TestRunningAppsStateInit:
    def test_suppress_bounce_initially_true(self):
        from linxdock.dock_bar_state import RunningAppsState

        class _Stub(RunningAppsState):
            def __init__(self):
                self._init_running_apps_state()

        s = _Stub()
        assert s._suppress_bounce is True

    def test_running_icons_initially_empty_list(self):
        from linxdock.dock_bar_state import RunningAppsState

        class _Stub(RunningAppsState):
            def __init__(self):
                self._init_running_apps_state()

        s = _Stub()
        assert s.running_icons == []


# ---------------------------------------------------------------------------
# context_menu: pure-logic helpers (no QWidget construction)
# ---------------------------------------------------------------------------


class TestCleanEnv:
    def test_removes_qt_wayland_shell_integration(self):
        from linxdock.context_menu import _clean_env

        with patch.dict(os.environ, {"QT_WAYLAND_SHELL_INTEGRATION": "layer-shell"}):
            env = _clean_env()
            assert "QT_WAYLAND_SHELL_INTEGRATION" not in env

    def test_other_vars_preserved(self):
        from linxdock.context_menu import _clean_env

        with patch.dict(
            os.environ, {"HOME": "/home/test", "QT_WAYLAND_SHELL_INTEGRATION": "x"}
        ):
            env = _clean_env()
            assert env.get("HOME") == "/home/test"

    def test_returns_copy_not_original(self):
        from linxdock.context_menu import _clean_env

        env = _clean_env()
        env["FAKE_KEY"] = "value"
        assert "FAKE_KEY" not in os.environ


class TestTruncateTitle:
    def test_short_title_unchanged(self):
        from linxdock.context_menu import _truncate_title

        assert _truncate_title("Hello") == "Hello"

    def test_exact_length_unchanged(self):
        from linxdock.context_menu import _truncate_title

        s = "a" * 40
        assert _truncate_title(s) == s

    def test_long_title_truncated_with_ellipsis(self):
        from linxdock.context_menu import _truncate_title

        s = "a" * 50
        result = _truncate_title(s)
        assert result.endswith("…")
        assert len(result) == 40

    def test_empty_string_returns_untitled(self):
        from linxdock.context_menu import _truncate_title

        assert _truncate_title("") == "Untitled"

    def test_none_equivalent_empty_returns_untitled(self):
        from linxdock.context_menu import _truncate_title

        # Empty string is falsy
        assert _truncate_title("") == "Untitled"

    def test_custom_max_length(self):
        from linxdock.context_menu import _truncate_title

        result = _truncate_title("hello world", max_length=8)
        assert len(result) == 8
        assert result.endswith("…")


class TestDockBarOf:
    def test_widget_with_icon_slots_returns_itself(self):
        from linxdock.context_menu import _dock_bar_of

        obj = MagicMock()
        obj._icon_slots = []
        result = _dock_bar_of(obj)
        assert result is obj

    def test_widget_without_icon_slots_returns_none_if_no_parent(self):
        from linxdock.context_menu import _dock_bar_of

        obj = MagicMock(spec=[])  # no attributes
        obj.parent = MagicMock(return_value=None)
        result = _dock_bar_of(obj)
        assert result is None

    def test_child_widget_finds_parent_dock_bar(self):
        from linxdock.context_menu import _dock_bar_of

        parent = MagicMock()
        parent._icon_slots = []
        parent.parent = MagicMock(return_value=None)
        child = MagicMock(spec=["parent"])
        child.parent = MagicMock(return_value=parent)
        result = _dock_bar_of(child)
        assert result is parent


# ---------------------------------------------------------------------------
# animations: Qt-widget-based functions (need QApplication)
# ---------------------------------------------------------------------------


class TestCreateAnimations:
    """Test that animation factory functions return the right Qt types."""

    def _make_widget(self):
        """Return a minimal QWidget."""
        from PyQt6.QtWidgets import QApplication, QWidget

        QApplication.instance() or QApplication([])
        w = QWidget()
        w.setObjectName("test-widget")
        return w

    def test_create_bounce_animation_returns_group(self):
        from PyQt6.QtCore import QSequentialAnimationGroup

        from linxdock.animations import create_bounce_animation

        w = self._make_widget()
        group = create_bounce_animation(w, height=20)
        assert isinstance(group, QSequentialAnimationGroup)
        assert group.animationCount() == 6  # 3 bounces × 2 (up+down)

    def test_create_zoom_animation_returns_property_animation(self):
        from PyQt6.QtCore import QPropertyAnimation

        from linxdock.animations import create_zoom_animation

        w = self._make_widget()
        anim = create_zoom_animation(w, 1.5)
        assert isinstance(anim, QPropertyAnimation)
        assert anim.duration() == 150

    def test_create_slide_animation_returns_property_animation(self):
        from PyQt6.QtCore import QPoint, QPropertyAnimation

        from linxdock.animations import create_slide_animation

        w = self._make_widget()
        anim = create_slide_animation(w, QPoint(100, 100))
        assert isinstance(anim, QPropertyAnimation)
        assert anim.duration() == 200

    def test_create_fade_animation_returns_property_animation(self):
        from PyQt6.QtCore import QPropertyAnimation

        from linxdock.animations import create_fade_animation

        w = self._make_widget()
        anim = create_fade_animation(w, 0.5)
        assert isinstance(anim, QPropertyAnimation)
        assert anim.duration() == 200

    def test_create_poof_animation_returns_property_animation(self):
        from PyQt6.QtCore import QPropertyAnimation

        from linxdock.animations import POOF_DURATION_MS, create_poof_animation

        w = self._make_widget()
        anim = create_poof_animation(w)
        assert isinstance(anim, QPropertyAnimation)
        assert anim.duration() == POOF_DURATION_MS


# ---------------------------------------------------------------------------
# dock_bar_state: update_running_apps with mocked dock bar
# ---------------------------------------------------------------------------


class TestRunningAppsStateUpdate:
    """Test update_running_apps with a minimal stub DockBar."""

    def _make_dock_bar_stub(self, config=None):
        from linxdock.config import DockConfig
        from linxdock.dock_bar_state import RunningAppsState

        class StubDockBar(RunningAppsState):
            def __init__(self):
                self.config = config or DockConfig()
                self.pinned_icons = []
                self._reset_calls = 0
                self._place_calls = 0
                self._update_calls = 0
                self._init_running_apps_state()

            def _reset_scales(self):
                self._reset_calls += 1

            def _place_hit_widgets(self):
                self._place_calls += 1

            def update(self):
                self._update_calls += 1

            def setParent(self, parent):
                pass

        return StubDockBar()

    def test_update_with_empty_apps_no_error(self):
        stub = self._make_dock_bar_stub()
        stub.update_running_apps({})
        assert stub._reset_calls == 1
        assert stub._update_calls == 1

    def test_suppress_bounce_cleared_after_first_update(self):
        stub = self._make_dock_bar_stub()
        assert stub._suppress_bounce is True
        stub.update_running_apps({})
        assert stub._suppress_bounce is False

    def test_last_running_set(self):
        stub = self._make_dock_bar_stub()
        apps = {"/app.desktop": [(1, "My App")]}
        stub.update_running_apps(apps)
        assert stub.is_app_running("/app.desktop") is True

    def test_snapshot_copy_independent(self):
        stub = self._make_dock_bar_stub()
        apps = {"/app.desktop": [(1, "My App")]}
        stub.update_running_apps(apps)
        snap = stub.get_last_running_snapshot()
        snap["/other.desktop"] = []
        assert "/other.desktop" not in stub._last_running

    def test_window_ids_from_last_running(self):
        stub = self._make_dock_bar_stub()
        apps = {"/app.desktop": [(1, "Title"), (2, "Other")]}
        stub.update_running_apps(apps)
        wids = stub.get_window_ids("/app.desktop")
        assert wids == [1, 2]
