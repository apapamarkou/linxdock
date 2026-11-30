"""Configuration management for linxdock."""

import logging
import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path

import tomli_w

logger = logging.getLogger(__name__)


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
    """Return default configuration with some pinned apps."""
    config = DockConfig()

    # Add some default pinned apps (if they exist)
    default_apps = [
        "/usr/share/applications/firefox.desktop",
        "/usr/share/applications/org.kde.konsole.desktop",
        "/usr/share/applications/org.kde.dolphin.desktop",
        "/usr/share/applications/code-oss.desktop",
    ]

    for app_path in default_apps:
        if Path(app_path).exists():
            config.pinned_apps.append(app_path)

    return config


def load_config(path: Path | None = None) -> DockConfig:
    """Load configuration from TOML file."""
    config_path = path or get_config_path()

    if not config_path.exists():
        logger.info("Config file not found, using defaults")
        return get_default_config()

    try:
        with open(config_path, "rb") as f:
            data = tomllib.load(f)

        # Convert nested appearance dict
        if "appearance" in data and isinstance(data["appearance"], dict):
            data["appearance"] = AppearanceConfig(**data["appearance"])

        config = DockConfig(**data)
        logger.info(f"Loaded config from {config_path}")
        return config

    except (OSError, tomllib.TOMLDecodeError) as e:
        logger.error(f"Failed to load config: {e}")
        return get_default_config()


def save_config(config: DockConfig, path: Path | None = None) -> bool:
    """Save configuration to TOML file."""
    config_path = path or get_config_path()

    try:
        config_dict = asdict(config)
        with open(config_path, "wb") as f:
            tomli_w.dump(config_dict, f)
        logger.info(f"Saved config to {config_path}")
        return True
    except OSError as e:
        logger.error(f"Failed to save config: {e}")
        return False
