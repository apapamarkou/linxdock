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


def test_validate_pinned_folders_invalid_types():
    """Test that invalid folder structures are cleaned up."""
    config = DockConfig(
        pinned_folders={
            "Valid": ["/path/one.desktop", "/path/two.desktop"],
            123: ["should", "be", "removed"],  # Invalid key
            "InvalidValue": "not a list",  # Invalid value
            "MixedTypes": ["/valid.desktop", 456, None, "/another.desktop"],
        }
    )

    validated = validate_config(config)
    assert "Valid" in validated.pinned_folders
    assert 123 not in validated.pinned_folders
    assert "InvalidValue" not in validated.pinned_folders
    assert "MixedTypes" in validated.pinned_folders
    assert len(validated.pinned_folders["MixedTypes"]) == 2


def test_atomic_save_uses_temp_file_then_replace(tmp_path):
    """save_config() writes to a temp file first, then atomically replaces the final path."""
    import os
    from unittest.mock import call, patch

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

    with patch("linxdock.config.tempfile.NamedTemporaryFile", side_effect=capturing_named_temp):
        with patch("linxdock.config.tomli_w.dump", side_effect=OSError("disk full")):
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

    with patch("linxdock.config.tempfile.NamedTemporaryFile", side_effect=capturing_ntf):
        with patch("linxdock.config.os.replace", side_effect=OSError("simulated kill during replace")):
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
