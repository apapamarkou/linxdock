"""Configuration management for linxdock."""

import logging
import os
import tempfile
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

    # Pinned home-directory folders (filesystem paths shown as recent-files fans)
    pinned_home_folders: list[str] = field(default_factory=list)
    # Per-folder view type: "grid" | "list" | "fan_stack"
    home_folder_views: dict[str, str] = field(default_factory=dict)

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


def _clamp(value, lo, hi, default, name, errors: list):
    """Clamp a numeric value to [lo, hi], collecting a message when out of range."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        errors.append(f"{name}: invalid type, using default {default}")
        return default
    if value < lo or value > hi:
        errors.append(f"{name} out of range [{lo}, {hi}], clamped")
    return max(lo, min(hi, value))


def _validate_string_list(value: list, name: str, errors: list) -> list[str]:
    """Validate that all items in a list are strings."""
    if not isinstance(value, list):
        errors.append(
            f"{name}: expected list, got {type(value).__name__}, using empty list"
        )
        return []

    result = []
    for i, item in enumerate(value):
        if isinstance(item, str):
            result.append(item)
        else:
            errors.append(
                f"{name}[{i}]: expected string, got {type(item).__name__}, skipped"
            )

    return result


def _validate_dict_of_string_lists(
    value: dict, name: str, errors: list
) -> dict[str, list[str]]:
    """Validate that value is dict[str, list[str]]."""
    if not isinstance(value, dict):
        errors.append(
            f"{name}: expected dict, got {type(value).__name__}, using empty dict"
        )
        return {}

    result = {}
    for key, val in value.items():
        if not isinstance(key, str):
            errors.append(
                f"{name}: key must be string, got {type(key).__name__}, skipped"
            )
            continue

        if not isinstance(val, list):
            errors.append(
                f"{name}[{key}]: expected list, got {type(val).__name__}, skipped"
            )
            continue

        string_list = []
        for i, item in enumerate(val):
            if isinstance(item, str):
                string_list.append(item)
            else:
                errors.append(
                    f"{name}[{key}][{i}]: expected string, got {type(item).__name__}, skipped"
                )

        result[key] = string_list

    return result


def _validate_dict_of_strings(value: dict, name: str, errors: list) -> dict[str, str]:
    """Validate that value is dict[str, str]."""
    if not isinstance(value, dict):
        errors.append(
            f"{name}: expected dict, got {type(value).__name__}, using empty dict"
        )
        return {}

    result = {}
    for key, val in value.items():
        if not isinstance(key, str):
            errors.append(
                f"{name}: key must be string, got {type(key).__name__}, skipped"
            )
            continue

        if isinstance(val, str):
            result[key] = val
        else:
            errors.append(
                f"{name}[{key}]: expected string, got {type(val).__name__}, skipped"
            )

    return result


def _is_hex_color(value: str) -> bool:
    if not isinstance(value, str) or len(value) != 7 or value[0] != "#":
        return False
    return all(c in "0123456789abcdefABCDEF" for c in value[1:])


def _parse_color(value: str) -> str:
    """Parse color string and convert to #rrggbb format.

    Accepts:
    - #rrggbb
    - #rrggbbaa (alpha stripped)
    - rgba(r, g, b, a) - converted to hex
    - rgb(r, g, b) - converted to hex

    Returns #rrggbb or default "#1e1e2e" on error.
    """
    import re

    if not isinstance(value, str):
        return "#1e1e2e"

    value = value.strip()

    if value.startswith("#"):
        hex_part = value[1:7]  # Take first 6 chars after #
        if len(hex_part) == 6 and all(
            c in "0123456789abcdefABCDEF" for c in hex_part
        ):
            return f"#{hex_part}"
        return "#1e1e2e"

    rgb_match = re.match(
        r"rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*[\d.]+)?\)", value
    )
    if rgb_match:
        r, g, b = [int(x) for x in rgb_match.groups()]
        if all(0 <= c <= 255 for c in (r, g, b)):
            return f"#{r:02x}{g:02x}{b:02x}"

    return "#1e1e2e"


def _migrate_legacy_keys(data: dict) -> dict:
    """Migrate deprecated config keys to current names.

    Returns a new dict with migrated keys and logs warnings.
    """
    migrations = {
        "zoom_scale": "zoom_factor",
        "auto_hide_enabled": "auto_hide",
    }

    migrated = data.copy()
    for old_key, new_key in migrations.items():
        if old_key in migrated:
            if new_key not in migrated:
                migrated[new_key] = migrated[old_key]
                logger.warning(
                    f"Config key '{old_key}' is deprecated, use '{new_key}' instead"
                )
            del migrated[old_key]

    # Remove unsupported keys
    unsupported = ["indicator_color"]
    for key in unsupported:
        if key in migrated:
            logger.warning(f"Config key '{key}' is not supported and will be ignored")
            del migrated[key]

    return migrated


def validate_config(config: DockConfig) -> DockConfig:
    """Validate and clamp a DockConfig per the spec's validation table.

    Invalid values are clamped/ reset to defaults; a warning is logged.
    """
    errors: list[str] = []

    if config.position not in ("bottom", "left", "right", "top"):
        errors.append("position: invalid, must be bottom, left or right")
        config.position = "bottom"

    config.icon_size = int(_clamp(config.icon_size, 32, 128, 48, "icon_size", errors))
    config.auto_hide_delay_ms = int(
        _clamp(config.auto_hide_delay_ms, 0, 5000, 300, "auto_hide_delay_ms", errors)
    )
    config.transparency = _clamp(
        config.transparency, 0.0, 1.0, 0.85, "transparency", errors
    )
    config.zoom_factor = _clamp(
        config.zoom_factor, 1.25, 1.75, 1.5, "zoom_factor", errors
    )
    config.zoom_range = int(_clamp(config.zoom_range, 1, 5, 3, "zoom_range", errors))
    config.label_font_size = int(
        _clamp(config.label_font_size, 8, 24, 11, "label_font_size", errors)
    )

    ap = config.appearance
    ap.border_radius = int(_clamp(ap.border_radius, 5, 50, 16, "border_radius", errors))
    ap.padding = int(_clamp(ap.padding, 0, 32, 8, "padding", errors))
    ap.icon_spacing = int(_clamp(ap.icon_spacing, 0, 20, 6, "icon_spacing", errors))
    parsed = _parse_color(ap.background_color)
    if parsed != ap.background_color:
        if parsed == "#1e1e2e":
            errors.append(
                f"background_color: invalid format {ap.background_color!r}, using default"
            )
        else:
            errors.append(
                f"background_color: converted {ap.background_color!r} to {parsed}"
            )
        ap.background_color = parsed

    # Validate types before pruning (non-strings would crash Path.exists())
    config.pinned_apps = _validate_string_list(
        config.pinned_apps, "pinned_apps", errors
    )
    config.pinned_folders = _validate_dict_of_string_lists(
        config.pinned_folders, "pinned_folders", errors
    )
    config.home_folder_views = _validate_dict_of_strings(
        config.home_folder_views, "home_folder_views", errors
    )

    # Prune pinned entries that no longer exist
    valid_pins = [
        p for p in config.pinned_apps if p == "::separator::" or Path(p).exists()
    ]
    if len(valid_pins) != len(config.pinned_apps):
        errors.append(
            "pinned_apps: removed entries whose .desktop files no longer exist"
        )
    config.pinned_apps = valid_pins

    if config.multi_monitor not in ("all", "primary"):
        config.multi_monitor = "all"

    if errors:
        logger.warning(f"Config validation: {'; '.join(errors)}")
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

        # Migrate deprecated keys
        data = _migrate_legacy_keys(data)

        # Convert nested appearance dict
        if "appearance" in data and isinstance(data["appearance"], dict):
            data["appearance"] = AppearanceConfig(**data["appearance"])

        config = DockConfig(**data)
        config = validate_config(config)
        logger.info(f"Loaded config from {config_path}")
        return config

    except (OSError, ValueError, KeyError, TypeError, tomllib.TOMLDecodeError) as e:
        logger.error(f"Failed to load config: {e}")
        return get_default_config()


def save_config(config: DockConfig, path: Path | None = None) -> bool:
    """Save configuration to TOML file atomically via a temp file + os.replace()."""
    config_path = path or get_config_path()
    config_dict = asdict(config)
    tmp_path: str | None = None

    try:
        with tempfile.NamedTemporaryFile(
            dir=config_path.parent, delete=False, suffix=".tmp", mode="wb"
        ) as tmp:
            tmp_path = tmp.name
            tomli_w.dump(config_dict, tmp)

        os.replace(tmp_path, config_path)
        logger.info(f"Saved config to {config_path}")
        return True
    except Exception as e:
        logger.error(f"Failed to save config: {e}")
        return False
    finally:
        if tmp_path is not None and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
