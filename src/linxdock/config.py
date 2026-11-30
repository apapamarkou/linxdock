"""Configuration management for linxdock."""

import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any
import logging

# Python 3.11+ has tomllib in stdlib
if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

import tomli_w


@dataclass
class AppearanceConfig:
    """Visual appearance settings."""
    background_color: str = "#1e1e2e"
    border_radius: int = 16
    padding: int = 8
    icon_spacing: int = 6


@dataclass
class DockConfig:
    """Main configuration dataclass."""
    # Position and size
    position: str = "bottom"
    icon_size: int = 48
    
    # Auto-hide
    auto_hide: bool = False
    auto_hide_delay_ms: int = 300
    
    # Visual effects
    transparency: float = 0.85
    zoom_enabled: bool = True
    zoom_factor: float = 1.5
    zoom_range: int = 3
    
    # Labels
    show_labels: bool = False
    label_font_size: int = 11
    
    # Behavior
    click_to_minimize: bool = True
    right_click_raises: bool = False
    bounce_on_launch: bool = True
    bounce_on_notify: bool = True
    
    # Appearance
    appearance: AppearanceConfig = field(default_factory=AppearanceConfig)
    
    # Pinned apps
    pinned_apps: list[str] = field(default_factory=list)
    pinned_folders: dict[str, list[str]] = field(default_factory=dict)
    
    # Advanced
    multi_monitor: str = "all"
    workspace_awareness: bool = False


def get_config_path() -> Path:
    """Return path to user config file."""
    config_dir = Path.home() / ".config" / "linxdock"
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir / "config.toml"


def get_default_config() -> DockConfig:
    """Return default configuration."""
    return DockConfig()


def load_config(path: Path | None = None) -> DockConfig:
    """Load configuration from TOML file."""
    config_path = path or get_config_path()
    
    if not config_path.exists():
        logging.info(f"Config file not found, using defaults")
        return get_default_config()
    
    try:
        with open(config_path, 'rb') as f:
            data = tomllib.load(f)
        
        # Convert nested appearance dict
        if 'appearance' in data and isinstance(data['appearance'], dict):
            data['appearance'] = AppearanceConfig(**data['appearance'])
        
        config = DockConfig(**data)
        logging.info(f"Loaded config from {config_path}")
        return config
    
    except Exception as e:
        logging.error(f"Failed to load config: {e}")
        return get_default_config()


def save_config(config: DockConfig, path: Path | None = None) -> bool:
    """Save configuration to TOML file."""
    config_path = path or get_config_path()
    
    try:
        config_dict = asdict(config)
        with open(config_path, 'wb') as f:
            tomli_w.dump(config_dict, f)
        logging.info(f"Saved config to {config_path}")
        return True
    except Exception as e:
        logging.error(f"Failed to save config: {e}")
        return False