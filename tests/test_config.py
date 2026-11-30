"""Tests for config module."""

from pathlib import Path
from linxdock.config import DockConfig, get_default_config, load_config, save_config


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