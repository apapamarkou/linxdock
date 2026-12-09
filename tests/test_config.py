"""Tests for config module."""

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
