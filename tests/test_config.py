"""Tests for config module."""

from pathlib import Path

from linxdock.config import (
    DockConfig,
    get_default_config,
    load_config,
    save_config,
    validate_config,
)


def test_default_config():
    """Test default configuration values."""
    config = get_default_config()
    assert config.position == "bottom"
    assert config.icon_size == 48
    assert config.transparency == 0.85


def test_save_and_load_config(tmp_path):
    """Test saving and loading configuration."""
    config = get_default_config()
    config.icon_size = 64
    config.position = "left"

    test_path = tmp_path / "config.toml"
    assert save_config(config, test_path)

    loaded_config = load_config(test_path)
    assert loaded_config.icon_size == 64
    assert loaded_config.position == "left"


def test_validate_pinned_apps_invalid_types(tmp_path):
    """Non-string items in pinned_apps are removed; valid strings are kept."""
    # Create real .desktop files so they survive the path-existence prune step
    valid1 = tmp_path / "valid1.desktop"
    valid2 = tmp_path / "valid2.desktop"
    valid1.write_text("[Desktop Entry]\nName=App1\n")
    valid2.write_text("[Desktop Entry]\nName=App2\n")

    config = DockConfig(
        pinned_apps=[
            str(valid1),
            123,  # Invalid - integer
            None,  # Invalid - NoneType
            str(valid2),
        ]
    )

    validated = validate_config(config)

    assert len(validated.pinned_apps) == 2
    assert 123 not in validated.pinned_apps
    assert None not in validated.pinned_apps
    assert str(valid1) in validated.pinned_apps
    assert str(valid2) in validated.pinned_apps


def test_atomic_save_uses_temp_file_then_replace(tmp_path):
    """save_config() writes to a temp file first, then atomically replaces the final path."""
    import os
    from unittest.mock import patch

    config = DockConfig(icon_size=56)
    config_path = tmp_path / "config.toml"

    # Capture the temp file path that os.replace is called with
    replaced_calls = []
    real_replace = os.replace

    def recording_replace(src, dst):
        replaced_calls.append((src, dst))
        real_replace(src, dst)

    with patch("linxdock.config.os.replace", side_effect=recording_replace):
        result = save_config(config, config_path)

    assert result is True
    assert config_path.exists()

    # os.replace must have been called exactly once
    assert len(replaced_calls) == 1
    src, dst = replaced_calls[0]

    # The source was a temp file (different path from the final destination)
    assert Path(src) != config_path

    # The destination is the actual config path
    assert Path(dst) == config_path

    # The temp file is gone after a successful save (cleaned up)
    assert not os.path.exists(src)


def test_atomic_save_cleans_up_temp_file_on_write_error(tmp_path):
    """If the write fails, the temp file is cleaned up and False is returned."""
    import os
    from unittest.mock import patch

    config = DockConfig(icon_size=56)
    config_path = tmp_path / "config.toml"

    # Collect temp file paths created during the call
    created_tmp_files = []
    real_named_temp = __import__("tempfile").NamedTemporaryFile

    def capturing_named_temp(**kwargs):
        f = real_named_temp(**kwargs)
        created_tmp_files.append(f.name)
        return f

    with (
        patch(
            "linxdock.config.tempfile.NamedTemporaryFile",
            side_effect=capturing_named_temp,
        ),
        patch("linxdock.config.tomli_w.dump", side_effect=OSError("disk full")),
    ):
        result = save_config(config, config_path)

    assert result is False
    # The final config file should NOT have been created
    assert not config_path.exists()
    # Any temp file that was created must have been cleaned up
    for tmp_file in created_tmp_files:
        assert not os.path.exists(tmp_file), f"Temp file not cleaned up: {tmp_file}"


def test_atomic_save_original_unchanged_on_replace_error(tmp_path):
    """If os.replace() raises (simulating kill during replace), the original is intact and temp file is cleaned up."""
    import os
    from unittest.mock import patch

    config_path = tmp_path / "config.toml"

    # Write an initial config so there is something to protect
    original = DockConfig(icon_size=48)
    assert save_config(original, config_path)
    original_content = config_path.read_bytes()

    new_config = DockConfig(icon_size=72)

    # Track the temp file that gets created
    created_tmp: list[str] = []
    real_ntf = __import__("tempfile").NamedTemporaryFile

    def capturing_ntf(**kwargs):
        f = real_ntf(**kwargs)
        created_tmp.append(f.name)
        return f

    with (
        patch("linxdock.config.tempfile.NamedTemporaryFile", side_effect=capturing_ntf),
        patch(
            "linxdock.config.os.replace",
            side_effect=OSError("simulated kill during replace"),
        ),
    ):
        result = save_config(new_config, config_path)

    assert result is False
    # Original file must be byte-for-byte unchanged
    assert config_path.read_bytes() == original_content
    # Temp file must have been cleaned up by the finally block
    for tmp_file in created_tmp:
        assert not os.path.exists(tmp_file), f"Temp file not cleaned up: {tmp_file}"


def test_validate_zoom_range():
    """Test that zoom_range is validated and clamped."""
    # Test value above maximum (5)
    config = DockConfig(zoom_range=99)
    validated = validate_config(config)
    assert validated.zoom_range == 5  # Clamped to max

    # Test value below minimum (1)
    config = DockConfig(zoom_range=-1)
    validated = validate_config(config)
    assert validated.zoom_range == 1  # Clamped to min

    # Test valid value within range
    config = DockConfig(zoom_range=3)
    validated = validate_config(config)
    assert validated.zoom_range == 3  # Valid, unchanged

    # Test boundary values
    config = DockConfig(zoom_range=1)
    validated = validate_config(config)
    assert validated.zoom_range == 1  # Min boundary

    config = DockConfig(zoom_range=5)
    validated = validate_config(config)
    assert validated.zoom_range == 5  # Max boundary


def test_parse_rgba_color():
    """Test that _parse_color() handles all supported color formats."""
    from linxdock.config import _parse_color

    # #rrggbb passes through unchanged
    assert _parse_color("#1e1e2e") == "#1e1e2e"
    assert _parse_color("#ff387b") == "#ff387b"
    assert _parse_color("#AABBCC") == "#AABBCC"

    # #rrggbbaa - alpha stripped, first 6 hex digits returned
    assert _parse_color("#1e1e2eff") == "#1e1e2e"
    assert _parse_color("#ff387b80") == "#ff387b"

    # rgba(r, g, b, a) - converted to hex
    assert _parse_color("rgba(30, 30, 46, 0.9)") == "#1e1e2e"
    assert _parse_color("rgba(255, 56, 123, 1.0)") == "#ff387b"
    assert _parse_color("rgba(0, 0, 0, 0)") == "#000000"
    assert _parse_color("rgba(255, 255, 255, 1)") == "#ffffff"

    # rgb(r, g, b) - converted to hex
    assert _parse_color("rgb(255, 56, 123)") == "#ff387b"
    assert _parse_color("rgb(0, 0, 0)") == "#000000"
    assert _parse_color("rgb(255, 255, 255)") == "#ffffff"

    # invalid inputs return the default "#1e1e2e"
    assert _parse_color("invalid") == "#1e1e2e"
    assert _parse_color("") == "#1e1e2e"
    assert _parse_color("#gg0000") == "#1e1e2e"  # non-hex chars
    assert _parse_color("#fff") == "#1e1e2e"  # too short
    assert _parse_color(None) == "#1e1e2e"  # wrong type
    assert _parse_color(123) == "#1e1e2e"  # wrong type


def test_readme_example_config(tmp_path):
    """Test that the README example config loads without errors and produces correct values.

    Validates Requirements 15 AC 2: config tests shall test loading the README example config.
    The README example uses: position, icon_size, auto_hide, auto_hide_delay_ms, transparency,
    zoom_enabled, zoom_factor, zoom_range, click_to_minimize, show_labels, label_font_size,
    and an [appearance] section with background_color, border_radius, padding, icon_spacing.
    """
    import tomli_w

    # Exact field values taken from the README example block
    readme_config = {
        "position": "bottom",
        "icon_size": 48,
        "auto_hide": False,
        "auto_hide_delay_ms": 300,
        "transparency": 0.85,
        "zoom_enabled": True,
        "zoom_factor": 1.5,
        "zoom_range": 3,
        "click_to_minimize": True,
        "appearance": {
            "background_color": "#1e1e2e",
            "border_radius": 16,
            "padding": 8,
            "icon_spacing": 6,
        },
    }

    config_path = tmp_path / "readme_example.toml"
    with open(config_path, "wb") as f:
        tomli_w.dump(readme_config, f)

    config = load_config(config_path)

    # Top-level fields
    assert config.position == "bottom"
    assert config.icon_size == 48
    assert config.auto_hide is False
    assert config.auto_hide_delay_ms == 300
    assert config.transparency == 0.85
    assert config.zoom_enabled is True
    assert config.zoom_factor == 1.5
    assert config.zoom_range == 3
    assert config.click_to_minimize is True

    # Appearance section
    assert config.appearance.background_color == "#1e1e2e"
    assert config.appearance.border_radius == 16
    assert config.appearance.padding == 8
    assert config.appearance.icon_spacing == 6


def test_readme_example_config_rgba_color_rejected(tmp_path):
    """rgba() background_color (old README format) falls back to default #rrggbb."""
    import tomli_w

    config_dict = {
        "appearance": {
            "background_color": "rgba(30, 30, 46, 0.9)",
        }
    }

    config_path = tmp_path / "rgba_color.toml"
    with open(config_path, "wb") as f:
        tomli_w.dump(config_dict, f)

    config = load_config(config_path)
    # rgba() is converted to #rrggbb by _parse_color, not rejected outright
    assert config.appearance.background_color == "#1e1e2e"


def test_unknown_keys_ignored_with_warning(tmp_path, caplog):
    """Unknown top-level keys in the config file are silently ignored and a warning is logged."""
    import logging

    import tomli_w

    config_dict = {
        "icon_size": 56,
        "unknown_key_one": "some_value",
        "another_unknown": 42,
    }

    config_path = tmp_path / "unknown_keys.toml"
    with open(config_path, "wb") as f:
        tomli_w.dump(config_dict, f)

    with caplog.at_level(logging.WARNING, logger="linxdock.config"):
        config = load_config(config_path)

    # Known keys are loaded normally
    assert config.icon_size == 56

    # Unknown keys produce warnings
    warned_keys = [r.message for r in caplog.records]
    assert any("unknown_key_one" in msg for msg in warned_keys)
    assert any("another_unknown" in msg for msg in warned_keys)


# --- Requirement 7.2/7.3: legacy confirm_trash_drop key ---


def test_confirm_trash_drop_removed_from_dockconfig():
    assert not hasattr(DockConfig(), "confirm_trash_drop")


def test_load_config_ignores_legacy_confirm_trash_drop(tmp_path):
    """A config with the removed confirm_trash_drop key loads; key is ignored."""
    path = tmp_path / "config.toml"
    path.write_text("icon_size = 48\nconfirm_trash_drop = false\n")
    loaded = load_config(path)
    assert loaded.icon_size == 48
    assert not hasattr(loaded, "confirm_trash_drop")


def test_nested_unknown_keys_filtered_with_warning(tmp_path, caplog):
    """Unknown keys in [appearance] are dropped with warning; known keys kept."""
    import logging
    import tomli_w

    config_dict = {
        "appearance": {
            "background_color": "#abcdef",
            "bogus": 1,
        }
    }

    config_path = tmp_path / "nested_unknown.toml"
    with open(config_path, "wb") as f:
        tomli_w.dump(config_dict, f)

    with caplog.at_level(logging.WARNING, logger="linxdock.config"):
        config = load_config(config_path)

    assert config.appearance.background_color == "#abcdef"
    warned = [r.message for r in caplog.records]
    assert any("bogus" in msg for msg in warned)


def test_pinned_home_folders_non_list_becomes_empty(tmp_path):
    """pinned_home_folders = 'abc' -> []"""
    import tomli_w

    config_dict = {
        "pinned_home_folders": "abc",
    }

    config_path = tmp_path / "non_list.toml"
    with open(config_path, "wb") as f:
        tomli_w.dump(config_dict, f)

    config = load_config(config_path)
    assert config.pinned_home_folders == []


def test_pinned_home_folders_filters_invalid_items(tmp_path):
    """pinned_home_folders = [1, '/home/x', ''] -> ['/home/x']"""
    import tomli_w

    config_dict = {
        "pinned_home_folders": [1, "/home/x", ""],
    }

    config_path = tmp_path / "filtered_list.toml"
    with open(config_path, "wb") as f:
        tomli_w.dump(config_dict, f)

    config = load_config(config_path)
    assert config.pinned_home_folders == ["/home/x"]


def test_position_validation_message_contains_top(caplog):
    """Invalid position message lists 'top, bottom, left or right'."""
    import logging

    config = DockConfig(position="invalid")
    with caplog.at_level(logging.WARNING, logger="linxdock.config"):
        validated = validate_config(config)
    assert validated.position == "bottom"
    logged = " ".join(r.message for r in caplog.records)
    assert "top" in logged
    assert "bottom" in logged
    assert "left" in logged
    assert "right" in logged


def test_load_config_backup_on_parse_failure(tmp_path):
    """On TOML parse failure, original config is backed up to .toml.bak and defaults returned."""
    invalid_toml = "this is = = bad\n"
    config_path = tmp_path / "config.toml"
    config_path.write_text(invalid_toml)

    config = load_config(config_path)

    # Defaults returned
    assert config.position == "bottom"
    assert config.icon_size == 48

    # Backup file exists with original content
    backup_path = config_path.with_suffix(".toml.bak")
    assert backup_path.exists()
    assert backup_path.read_text() == invalid_toml
