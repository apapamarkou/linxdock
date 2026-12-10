# linxdock Preferences Specification

This document provides complete specifications for the preferences system, including the DockConfig dataclass, preferences dialog UI, validation rules, and live reload behavior.

## Table of Contents

1. [DockConfig Dataclass](#dockconfig-dataclass)
2. [Preferences Dialog Layout](#preferences-dialog-layout)
3. [Live Reload vs Restart Matrix](#live-reload-vs-restart-matrix)
4. [Validation Rules](#validation-rules)
5. [Config File Location and Loading](#config-file-location-and-loading)

## DockConfig Dataclass

Complete Python dataclass definition for all configuration values:

```python
# /home/user/Projects/linxdock/src/linxdock/config.py

from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any
import sys

# Python 3.11+ has tomllib in stdlib, 3.10 and earlier need tomli
if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

import tomli_w  # For writing TOML


@dataclass
class AppearanceConfig:
    """Visual appearance settings for the dock."""
    background_color: str = "#1e1e2e"  # Hex color: #RRGGBB
    border_radius: int = 16            # 5-50 pixels
    padding: int = 8                   # 0-32 pixels (internal dock padding)
    icon_spacing: int = 6              # 0-20 pixels (space between icons)


@dataclass
class DockConfig:
    """Main configuration dataclass for linxdock.
    
    All settings are stored in this dataclass and persisted to
    ~/.config/linxdock/config.toml in TOML format.
    """
    
    # ========== Position and Size ==========
    position: str = "bottom"           # "bottom" | "left" | "right"
    icon_size: int = 48                # 32-128 pixels
    
    # ========== Auto-Hide Behavior ==========
    auto_hide: bool = False            # Enable auto-hide
    auto_hide_delay_ms: int = 300      # 0-5000 ms delay before hiding
    
    # ========== Visual Effects ==========
    transparency: float = 0.85         # 0.0-1.0 (0=invisible, 1=opaque)
    zoom_enabled: bool = True          # Enable hover zoom effect
    zoom_factor: float = 1.5           # 1.25-1.75 (magnification multiplier)
    zoom_range: int = 3                # 1-5 (number of icons affected)
    
    # ========== Labels ==========
    show_labels: bool = False          # Show app names below icons
    label_font_size: int = 11          # 8-24 pixels
    
    # ========== Behavior ==========
    click_to_minimize: bool = True     # Click running app to minimize
    right_click_raises: bool = False   # Right-click raises app windows
    bounce_on_launch: bool = True      # Bounce icon when app launches
    bounce_on_notify: bool = True      # Bounce icon on notification
    
    # ========== Appearance ==========
    appearance: AppearanceConfig = field(default_factory=AppearanceConfig)
    
    # ========== Pinned Apps ==========
    pinned_apps: list[str] = field(default_factory=list)  # .desktop file paths
    pinned_folders: dict[str, list[str]] = field(default_factory=dict)  # name -> paths
    
    # ========== Advanced (Restart Required) ==========
    multi_monitor: str = "all"         # "all" | "primary" | "monitor-0", "monitor-1", ...
    workspace_awareness: bool = False  # Show only apps from current workspace


def get_config_path() -> Path:
    """Return path to user config file."""
    config_dir = Path.home() / ".config" / "linxdock"
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir / "config.toml"


def get_system_config_path() -> Path:
    """Return path to system-wide config file."""
    return Path("/etc/linxdock/config.toml")


def get_default_config() -> DockConfig:
    """Return default configuration."""
    return DockConfig()


def load_config(path: Path | None = None) -> DockConfig:
    """Load configuration from TOML file.
    
    Loading order:
    1. Start with defaults from DockConfig dataclass
    2. Merge system config from /etc/linxdock/config.toml (if exists)
    3. Merge user config from ~/.config/linxdock/config.toml (if exists)
    4. Validate and fix invalid values
    
    Args:
        path: Optional custom config path (for testing)
    
    Returns:
        Loaded and validated DockConfig instance
    """
    import logging
    
    # Start with defaults
    config_dict = asdict(get_default_config())
    
    # Merge system config
    system_path = get_system_config_path()
    if system_path.exists():
        try:
            with open(system_path, 'rb') as f:
                system_config = tomllib.load(f)
            config_dict = merge_dicts(config_dict, system_config)
            logging.info(f"Loaded system config from {system_path}")
        except Exception as e:
            logging.warning(f"Failed to load system config: {e}")
    
    # Merge user config
    user_path = path or get_config_path()
    if user_path.exists():
        try:
            with open(user_path, 'rb') as f:
                user_config = tomllib.load(f)
            config_dict = merge_dicts(config_dict, user_config)
            logging.info(f"Loaded user config from {user_path}")
        except Exception as e:
            logging.error(f"Failed to load user config: {e}")
            logging.info("Using default configuration")
    else:
        logging.info(f"Config file not found at {user_path}, using defaults")
    
    # Convert nested appearance dict to AppearanceConfig
    if 'appearance' in config_dict and isinstance(config_dict['appearance'], dict):
        config_dict['appearance'] = AppearanceConfig(**config_dict['appearance'])
    
    # Create config object
    try:
        config = DockConfig(**config_dict)
    except TypeError as e:
        logging.error(f"Invalid config structure: {e}")
        config = get_default_config()
    
    # Validate and fix
    is_valid, errors = validate_config(config)
    if not is_valid:
        logging.warning(f"Config validation errors: {errors}")
        config = fix_invalid_config(config, errors)
    
    return config


def save_config(config: DockConfig, path: Path | None = None) -> bool:
    """Save configuration to TOML file.
    
    Args:
        config: DockConfig instance to save
        path: Optional custom path (default: ~/.config/linxdock/config.toml)
    
    Returns:
        True if saved successfully, False otherwise
    """
    import logging
    
    # Validate before saving
    is_valid, errors = validate_config(config)
    if not is_valid:
        logging.error(f"Cannot save invalid config: {errors}")
        return False
    
    target_path = path or get_config_path()
    
    try:
        # Convert to dict
        config_dict = asdict(config)
        
        # Ensure directory exists
        target_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Write TOML
        with open(target_path, 'wb') as f:
            tomli_w.dump(config_dict, f)
        
        logging.info(f"Saved config to {target_path}")
        return True
    
    except Exception as e:
        logging.error(f"Failed to save config: {e}")
        return False


def validate_config(config: DockConfig) -> tuple[bool, list[str]]:
    """Validate configuration values.
    
    Returns:
        (is_valid, errors) tuple
        - is_valid: True if all values valid
        - errors: List of error messages (empty if valid)
    """
    errors = []
    
    # Position
    if config.position not in ("bottom", "left", "right"):
        errors.append(f"Invalid position '{config.position}'. Must be bottom, left, or right.")
    
    # Icon size
    if not (32 <= config.icon_size <= 128):
        errors.append(f"Icon size {config.icon_size} out of range. Must be 32-128.")
    
    # Auto-hide delay
    if not (0 <= config.auto_hide_delay_ms <= 5000):
        errors.append(f"Auto-hide delay {config.auto_hide_delay_ms} out of range. Must be 0-5000.")
    
    # Transparency
    if not (0.0 <= config.transparency <= 1.0):
        errors.append(f"Transparency {config.transparency} out of range. Must be 0.0-1.0.")
    
    # Zoom factor
    if not (1.25 <= config.zoom_factor <= 1.75):
        errors.append(f"Zoom factor {config.zoom_factor} out of range. Must be 1.25-1.75.")
    
    # Zoom range
    if not (1 <= config.zoom_range <= 5):
        errors.append(f"Zoom range {config.zoom_range} out of range. Must be 1-5.")
    
    # Label font size
    if not (8 <= config.label_font_size <= 24):
        errors.append(f"Label font size {config.label_font_size} out of range. Must be 8-24.")
    
    # Border radius
    if not (5 <= config.appearance.border_radius <= 50):
        errors.append(f"Border radius {config.appearance.border_radius} out of range. Must be 5-50.")
    
    # Icon spacing
    if not (0 <= config.appearance.icon_spacing <= 20):
        errors.append(f"Icon spacing {config.appearance.icon_spacing} out of range. Must be 0-20.")
    
    # Padding
    if not (0 <= config.appearance.padding <= 32):
        errors.append(f"Padding {config.appearance.padding} out of range. Must be 0-32.")
    
    # Background color (hex format)
    import re
    if not re.match(r'^#[0-9A-Fa-f]{6}$', config.appearance.background_color):
        errors.append(f"Invalid background color '{config.appearance.background_color}'. Use #RRGGBB format.")
    
    # Multi-monitor
    if not (config.multi_monitor == "all" or 
            config.multi_monitor == "primary" or
            config.multi_monitor.startswith("monitor-")):
        errors.append(f"Invalid multi_monitor value '{config.multi_monitor}'.")
    
    return (len(errors) == 0, errors)


def fix_invalid_config(config: DockConfig, errors: list[str]) -> DockConfig:
    """Fix invalid config values by resetting to defaults.
    
    Args:
        config: DockConfig with invalid values
        errors: List of validation errors
    
    Returns:
        Fixed DockConfig instance
    """
    import logging
    
    defaults = get_default_config()
    
    for error in errors:
        if "position" in error:
            config.position = defaults.position
            logging.warning(f"Reset position to {defaults.position}")
        elif "Icon size" in error:
            config.icon_size = defaults.icon_size
            logging.warning(f"Reset icon_size to {defaults.icon_size}")
        elif "Auto-hide delay" in error:
            config.auto_hide_delay_ms = defaults.auto_hide_delay_ms
            logging.warning(f"Reset auto_hide_delay_ms to {defaults.auto_hide_delay_ms}")
        elif "Transparency" in error:
            config.transparency = defaults.transparency
            logging.warning(f"Reset transparency to {defaults.transparency}")
        elif "Zoom factor" in error:
            config.zoom_factor = defaults.zoom_factor
            logging.warning(f"Reset zoom_factor to {defaults.zoom_factor}")
        elif "Zoom range" in error:
            config.zoom_range = defaults.zoom_range
            logging.warning(f"Reset zoom_range to {defaults.zoom_range}")
        elif "Label font size" in error:
            config.label_font_size = defaults.label_font_size
            logging.warning(f"Reset label_font_size to {defaults.label_font_size}")
        elif "Border radius" in error:
            config.appearance.border_radius = defaults.appearance.border_radius
            logging.warning(f"Reset border_radius to {defaults.appearance.border_radius}")
        elif "Icon spacing" in error:
            config.appearance.icon_spacing = defaults.appearance.icon_spacing
            logging.warning(f"Reset icon_spacing to {defaults.appearance.icon_spacing}")
        elif "Padding" in error:
            config.appearance.padding = defaults.appearance.padding
            logging.warning(f"Reset padding to {defaults.appearance.padding}")
        elif "background color" in error:
            config.appearance.background_color = defaults.appearance.background_color
            logging.warning(f"Reset background_color to {defaults.appearance.background_color}")
        elif "multi_monitor" in error:
            config.multi_monitor = defaults.multi_monitor
            logging.warning(f"Reset multi_monitor to {defaults.multi_monitor}")
    
    return config


def merge_dicts(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge two dictionaries.
    
    Values in 'override' take precedence over 'base'.
    Nested dicts are merged recursively.
    """
    result = base.copy()
    
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = merge_dicts(result[key], value)
        else:
            result[key] = value
    
    return result
```

## Preferences Dialog Layout

Complete PyQt6 implementation of the preferences dialog:

```python
# /home/user/Projects/linxdock/src/linxdock/preferences.py

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QTabWidget,
    QWidget, QSlider, QSpinBox, QDoubleSpinBox, QCheckBox,
    QComboBox, QPushButton, QLabel, QDialogButtonBox, QColorDialog
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor
from .config import DockConfig, AppearanceConfig, save_config


class PreferencesDialog(QDialog):
    """Preferences dialog for linxdock configuration."""
    
    config_changed = pyqtSignal(DockConfig)  # Emitted when config changes
    
    def __init__(self, parent, config: DockConfig):
        super().__init__(parent)
        self.config = config.copy()  # Work on copy until applied
        self.original_config = config
        
        self.setWindowTitle("linxdock Preferences")
        self.setModal(True)
        self.setFixedSize(500, 450)
        self.setObjectName("PreferencesDialog")
        
        self.setup_ui()
        self.load_values()
    
    def setup_ui(self):
        """Create all UI elements."""
        layout = QVBoxLayout(self)
        
        # Tab widget
        self.tab_widget = QTabWidget()
        
        # Create tabs
        self.appearance_tab = AppearanceTab(self.config)
        self.behavior_tab = BehaviorTab(self.config)
        self.advanced_tab = AdvancedTab(self.config)
        
        self.tab_widget.addTab(self.appearance_tab, "Appearance")
        self.tab_widget.addTab(self.behavior_tab, "Behavior")
        self.tab_widget.addTab(self.advanced_tab, "Advanced")
        
        layout.addWidget(self.tab_widget)
        
        # Button box
        self.button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel |
            QDialogButtonBox.StandardButton.Apply
        )
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        self.button_box.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self.apply)
        
        layout.addWidget(self.button_box)
    
    def load_values(self):
        """Load config values into widgets."""
        self.appearance_tab.load_values(self.config)
        self.behavior_tab.load_values(self.config)
        self.advanced_tab.load_values(self.config)
    
    def get_config(self) -> DockConfig:
        """Read values from widgets and create new DockConfig."""
        # Get values from each tab
        appearance_values = self.appearance_tab.get_values()
        behavior_values = self.behavior_tab.get_values()
        advanced_values = self.advanced_tab.get_values()
        
        # Create new config (don't modify original until OK/Apply)
        new_config = DockConfig(
            # Appearance
            position=appearance_values['position'],
            icon_size=appearance_values['icon_size'],
            transparency=appearance_values['transparency'],
            appearance=AppearanceConfig(
                background_color=appearance_values['background_color'],
                border_radius=appearance_values['border_radius'],
                padding=self.config.appearance.padding,  # Not in UI yet
                icon_spacing=appearance_values['icon_spacing']
            ),
            # Behavior
            auto_hide=behavior_values['auto_hide'],
            auto_hide_delay_ms=behavior_values['auto_hide_delay_ms'],
            zoom_enabled=behavior_values['zoom_enabled'],
            zoom_factor=behavior_values['zoom_factor'],
            zoom_range=behavior_values['zoom_range'],
            click_to_minimize=behavior_values['click_to_minimize'],
            bounce_on_launch=behavior_values['bounce_on_launch'],
            bounce_on_notify=behavior_values['bounce_on_notify'],
            show_labels=behavior_values['show_labels'],
            label_font_size=behavior_values['label_font_size'],
            right_click_raises=behavior_values['right_click_raises'],
            # Advanced
            multi_monitor=advanced_values['multi_monitor'],
            workspace_awareness=advanced_values['workspace_awareness'],
            # Preserve pinned apps (not in preferences dialog)
            pinned_apps=self.config.pinned_apps.copy(),
            pinned_folders=self.config.pinned_folders.copy()
        )
        
        return new_config
    
    def apply(self):
        """Apply changes without closing dialog."""
        new_config = self.get_config()
        
        # Validate
        from .config import validate_config
        is_valid, errors = validate_config(new_config)
        if not is_valid:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "Invalid Configuration",
                              "Some values are invalid:\n" + "\n".join(errors))
            return
        
        # Save to file
        if save_config(new_config):
            self.config = new_config
            self.config_changed.emit(new_config)
        else:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.critical(self, "Save Failed",
                               "Failed to save configuration file.")
    
    def accept(self):
        """OK button: apply and close."""
        self.apply()
        super().accept()
    
    def reject(self):
        """Cancel button: close without applying uncommitted changes."""
        super().reject()


class AppearanceTab(QWidget):
    """Appearance settings tab."""
    
    def __init__(self, config: DockConfig):
        super().__init__()
        self.config = config
        self.setup_ui()
    
    def setup_ui(self):
        """Create appearance tab UI."""
        layout = QFormLayout(self)
        layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        
        # Icon Size (slider + spinbox, linked)
        icon_size_layout = QHBoxLayout()
        self.icon_size_slider = QSlider(Qt.Orientation.Horizontal)
        self.icon_size_slider.setRange(32, 128)
        self.icon_size_slider.setTickInterval(16)
        self.icon_size_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.icon_size_spinbox = QSpinBox()
        self.icon_size_spinbox.setRange(32, 128)
        self.icon_size_spinbox.setSuffix(" px")
        # Bidirectional link
        self.icon_size_slider.valueChanged.connect(self.icon_size_spinbox.setValue)
        self.icon_size_spinbox.valueChanged.connect(self.icon_size_slider.setValue)
        icon_size_layout.addWidget(self.icon_size_slider, 1)
        icon_size_layout.addWidget(self.icon_size_spinbox)
        layout.addRow("Icon Size:", icon_size_layout)
        
        # Transparency (slider + label)
        transparency_layout = QHBoxLayout()
        self.transparency_slider = QSlider(Qt.Orientation.Horizontal)
        self.transparency_slider.setRange(0, 100)
        self.transparency_slider.setTickInterval(10)
        self.transparency_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.transparency_label = QLabel("85%")
        self.transparency_slider.valueChanged.connect(
            lambda v: self.transparency_label.setText(f"{v}%")
        )
        transparency_layout.addWidget(self.transparency_slider, 1)
        transparency_layout.addWidget(self.transparency_label)
        layout.addRow("Transparency:", transparency_layout)
        
        # Position (combobox)
        self.position_combo = QComboBox()
        self.position_combo.addItems(["bottom", "left", "right"])
        layout.addRow("Position:", self.position_combo)
        
        # Background Color (button -> color dialog)
        self.bg_color_button = QPushButton()
        self.bg_color_button.setFixedSize(80, 30)
        self.bg_color_button.clicked.connect(self.choose_background_color)
        layout.addRow("Background Color:", self.bg_color_button)
        
        # Border Radius
        self.border_radius_spinbox = QSpinBox()
        self.border_radius_spinbox.setRange(5, 50)
        self.border_radius_spinbox.setSuffix(" px")
        layout.addRow("Border Radius:", self.border_radius_spinbox)
        
        # Icon Spacing
        self.icon_spacing_spinbox = QSpinBox()
        self.icon_spacing_spinbox.setRange(0, 20)
        self.icon_spacing_spinbox.setSuffix(" px")
        layout.addRow("Icon Spacing:", self.icon_spacing_spinbox)
    
    def choose_background_color(self):
        """Open color dialog to choose background color."""
        current_color = QColor(self.config.appearance.background_color)
        color = QColorDialog.getColor(current_color, self, "Choose Background Color")
        if color.isValid():
            self.bg_color_button.setStyleSheet(
                f"background-color: {color.name()}; border: 1px solid #666;"
            )
    
    def load_values(self, config: DockConfig):
        """Load values from config."""
        self.icon_size_spinbox.setValue(config.icon_size)
        self.transparency_slider.setValue(int(config.transparency * 100))
        self.position_combo.setCurrentText(config.position)
        self.bg_color_button.setStyleSheet(
            f"background-color: {config.appearance.background_color}; border: 1px solid #666;"
        )
        self.border_radius_spinbox.setValue(config.appearance.border_radius)
        self.icon_spacing_spinbox.setValue(config.appearance.icon_spacing)
    
    def get_values(self) -> dict:
        """Get values from widgets."""
        # Extract color from button stylesheet
        style = self.bg_color_button.styleSheet()
        import re
        match = re.search(r'background-color:\s*(#[0-9A-Fa-f]{6})', style)
        bg_color = match.group(1) if match else "#1e1e2e"
        
        return {
            'icon_size': self.icon_size_spinbox.value(),
            'transparency': self.transparency_slider.value() / 100.0,
            'position': self.position_combo.currentText(),
            'background_color': bg_color,
            'border_radius': self.border_radius_spinbox.value(),
            'icon_spacing': self.icon_spacing_spinbox.value()
        }


class BehaviorTab(QWidget):
    """Behavior settings tab."""
    
    def __init__(self, config: DockConfig):
        super().__init__()
        self.config = config
        self.setup_ui()
    
    def setup_ui(self):
        """Create behavior tab UI."""
        layout = QFormLayout(self)
        
        # Auto-hide
        self.auto_hide_checkbox = QCheckBox()
        self.auto_hide_checkbox.toggled.connect(self.on_auto_hide_toggled)
        layout.addRow("Auto-hide:", self.auto_hide_checkbox)
        
        # Auto-hide Delay (enabled only when auto-hide checked)
        self.auto_hide_delay_spinbox = QSpinBox()
        self.auto_hide_delay_spinbox.setRange(0, 5000)
        self.auto_hide_delay_spinbox.setSuffix(" ms")
        layout.addRow("Auto-hide Delay:", self.auto_hide_delay_spinbox)
        
        # Zoom Enabled
        self.zoom_enabled_checkbox = QCheckBox()
        self.zoom_enabled_checkbox.toggled.connect(self.on_zoom_enabled_toggled)
        layout.addRow("Zoom Effect:", self.zoom_enabled_checkbox)
        
        # Zoom Factor (enabled only when zoom checked)
        self.zoom_factor_spinbox = QDoubleSpinBox()
        self.zoom_factor_spinbox.setRange(1.25, 1.75)
        self.zoom_factor_spinbox.setSingleStep(0.1)
        self.zoom_factor_spinbox.setDecimals(1)
        layout.addRow("Zoom Factor:", self.zoom_factor_spinbox)
        
        # Zoom Range (enabled only when zoom checked)
        self.zoom_range_spinbox = QSpinBox()
        self.zoom_range_spinbox.setRange(1, 5)
        layout.addRow("Zoom Range:", self.zoom_range_spinbox)
        
        # Click to Minimize
        self.click_to_minimize_checkbox = QCheckBox()
        layout.addRow("Click to Minimize:", self.click_to_minimize_checkbox)
        
        # Bounce on Launch
        self.bounce_on_launch_checkbox = QCheckBox()
        layout.addRow("Bounce on Launch:", self.bounce_on_launch_checkbox)
        
        # Bounce on Notify
        self.bounce_on_notify_checkbox = QCheckBox()
        layout.addRow("Bounce on Notify:", self.bounce_on_notify_checkbox)
        
        # Show Labels
        self.show_labels_checkbox = QCheckBox()
        self.show_labels_checkbox.toggled.connect(self.on_show_labels_toggled)
        layout.addRow("Show Labels:", self.show_labels_checkbox)
        
        # Label Font Size (enabled only when show labels checked)
        self.label_font_size_spinbox = QSpinBox()
        self.label_font_size_spinbox.setRange(8, 24)
        self.label_font_size_spinbox.setSuffix(" px")
        layout.addRow("Label Font Size:", self.label_font_size_spinbox)
        
        # Right-click Raises
        self.right_click_raises_checkbox = QCheckBox()
        layout.addRow("Right-click Raises:", self.right_click_raises_checkbox)
    
    def on_auto_hide_toggled(self, checked: bool):
        """Enable/disable auto-hide delay spinbox."""
        self.auto_hide_delay_spinbox.setEnabled(checked)
    
    def on_zoom_enabled_toggled(self, checked: bool):
        """Enable/disable zoom factor and range spinboxes."""
        self.zoom_factor_spinbox.setEnabled(checked)
        self.zoom_range_spinbox.setEnabled(checked)
    
    def on_show_labels_toggled(self, checked: bool):
        """Enable/disable label font size spinbox."""
        self.label_font_size_spinbox.setEnabled(checked)
    
    def load_values(self, config: DockConfig):
        """Load values from config."""
        self.auto_hide_checkbox.setChecked(config.auto_hide)
        self.auto_hide_delay_spinbox.setValue(config.auto_hide_delay_ms)
        self.auto_hide_delay_spinbox.setEnabled(config.auto_hide)
        
        self.zoom_enabled_checkbox.setChecked(config.zoom_enabled)
        self.zoom_factor_spinbox.setValue(config.zoom_factor)
        self.zoom_range_spinbox.setValue(config.zoom_range)
        self.zoom_factor_spinbox.setEnabled(config.zoom_enabled)
        self.zoom_range_spinbox.setEnabled(config.zoom_enabled)
        
        self.click_to_minimize_checkbox.setChecked(config.click_to_minimize)
        self.bounce_on_launch_checkbox.setChecked(config.bounce_on_launch)
        self.bounce_on_notify_checkbox.setChecked(config.bounce_on_notify)
        
        self.show_labels_checkbox.setChecked(config.show_labels)
        self.label_font_size_spinbox.setValue(config.label_font_size)
        self.label_font_size_spinbox.setEnabled(config.show_labels)
        
        self.right_click_raises_checkbox.setChecked(config.right_click_raises)
    
    def get_values(self) -> dict:
        """Get values from widgets."""
        return {
            'auto_hide': self.auto_hide_checkbox.isChecked(),
            'auto_hide_delay_ms': self.auto_hide_delay_spinbox.value(),
            'zoom_enabled': self.zoom_enabled_checkbox.isChecked(),
            'zoom_factor': self.zoom_factor_spinbox.value(),
            'zoom_range': self.zoom_range_spinbox.value(),
            'click_to_minimize': self.click_to_minimize_checkbox.isChecked(),
            'bounce_on_launch': self.bounce_on_launch_checkbox.isChecked(),
            'bounce_on_notify': self.bounce_on_notify_checkbox.isChecked(),
            'show_labels': self.show_labels_checkbox.isChecked(),
            'label_font_size': self.label_font_size_spinbox.value(),
            'right_click_raises': self.right_click_raises_checkbox.isChecked()
        }


class AdvancedTab(QWidget):
    """Advanced settings tab (restart required)."""
    
    def __init__(self, config: DockConfig):
        super().__init__()
        self.config = config
        self.setup_ui()
    
    def setup_ui(self):
        """Create advanced tab UI."""
        layout = QFormLayout(self)
        
        # Restart notice
        notice = QLabel("⚠️ Changes in this tab require restarting linxdock")
        notice.setStyleSheet("color: #f9e2af; font-weight: bold; padding: 8px;")
        layout.addRow(notice)
        
        # Multi-monitor
        self.multi_monitor_combo = QComboBox()
        self.multi_monitor_combo.addItems(["all", "primary", "monitor-0", "monitor-1", "monitor-2"])
        layout.addRow("Multi-monitor:", self.multi_monitor_combo)
        
        # Workspace Awareness
        self.workspace_awareness_checkbox = QCheckBox()
        layout.addRow("Workspace Awareness:", self.workspace_awareness_checkbox)
    
    def load_values(self, config: DockConfig):
        """Load values from config."""
        self.multi_monitor_combo.setCurrentText(config.multi_monitor)
        self.workspace_awareness_checkbox.setChecked(config.workspace_awareness)
    
    def get_values(self) -> dict:
        """Get values from widgets."""
        return {
            'multi_monitor': self.multi_monitor_combo.currentText(),
            'workspace_awareness': self.workspace_awareness_checkbox.isChecked()
        }
```

## Live Reload vs Restart Matrix

Table showing which config changes apply immediately vs require restart:

| Config Key | Live Reload | Restart Required | Notes |
|------------|-------------|------------------|-------|
| `position` | ✅ Yes | ❌ No | Dock moves to new edge immediately |
| `icon_size` | ✅ Yes | ❌ No | Icons resize with animation |
| `auto_hide` | ✅ Yes | ❌ No | Auto-hide behavior changes immediately |
| `auto_hide_delay_ms` | ✅ Yes | ❌ No | New delay used for next hide cycle |
| `transparency` | ✅ Yes | ❌ No | Window opacity updates immediately |
| `zoom_enabled` | ✅ Yes | ❌ No | Zoom effect enabled/disabled |
| `zoom_factor` | ✅ Yes | ❌ No | New zoom scale applied to next hover |
| `zoom_range` | ✅ Yes | ❌ No | Zoom curve recalculated |
| `show_labels` | ✅ Yes | ❌ No | Labels shown/hidden immediately |
| `label_font_size` | ✅ Yes | ❌ No | Font size updates immediately |
| `click_to_minimize` | ✅ Yes | ❌ No | Behavior changes on next click |
| `right_click_raises` | ✅ Yes | ❌ No | Behavior changes on next right-click |
| `bounce_on_launch` | ✅ Yes | ❌ No | Used for next launch |
| `bounce_on_notify` | ✅ Yes | ❌ No | Used for next notification |
| `appearance.background_color` | ✅ Yes | ❌ No | Stylesheet regenerated |
| `appearance.border_radius` | ✅ Yes | ❌ No | Stylesheet regenerated |
| `appearance.padding` | ✅ Yes | ❌ No | Layout recalculated |
| `appearance.icon_spacing` | ✅ Yes | ❌ No | Layout recalculated |
| `pinned_apps` | ✅ Yes | ❌ No | Icons added/removed dynamically |
| `pinned_folders` | ✅ Yes | ❌ No | Folder contents updated |
| `multi_monitor` | ❌ No | ✅ Yes | Requires recreating windows |
| `workspace_awareness` | ❌ No | ✅ Yes | Requires reconnecting to WM signals |

**Implementation:**
```python
class DockWindow(QMainWindow):
    def apply_config(self, new_config: DockConfig):
        """Apply configuration changes.
        
        Most changes apply immediately (live reload).
        Some require restart (shown in dialog).
        """
        old_config = self.config
        self.config = new_config
        
        # Check if restart required
        restart_needed = (
            old_config.multi_monitor != new_config.multi_monitor or
            old_config.workspace_awareness != new_config.workspace_awareness
        )
        
        if restart_needed:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.information(
                self,
                "Restart Required",
                "Some changes require restarting linxdock to take effect.\n\n"
                "Changed settings:\n"
                + ("- Multi-monitor\n" if old_config.multi_monitor != new_config.multi_monitor else "")
                + ("- Workspace awareness\n" if old_config.workspace_awareness != new_config.workspace_awareness else "")
            )
        
        # Apply live reload changes
        if old_config.position != new_config.position:
            self.position_dock()  # Move to new edge
        
        if old_config.icon_size != new_config.icon_size:
            self.dock_bar.update_icon_sizes(new_config.icon_size)
        
        if old_config.transparency != new_config.transparency:
            self.update_transparency()
        
        # Regenerate stylesheet if appearance changed
        if (old_config.appearance != new_config.appearance or
            old_config.icon_size != new_config.icon_size):
            self.setStyleSheet(get_stylesheet(new_config))
            self.dock_bar.update()  # Force repaint
        
        # Update dock bar config
        self.dock_bar.config = new_config
```

## Validation Rules

Complete validation table:

| Config Key | Type | Min | Max | Allowed Values | Default | Error Message |
|------------|------|-----|-----|----------------|---------|---------------|
| `position` | str | — | — | "bottom", "left", "right" | "bottom" | "Invalid position. Must be bottom, left, or right." |
| `icon_size` | int | 32 | 128 | — | 48 | "Icon size must be between 32 and 128 pixels." |
| `auto_hide` | bool | — | — | true, false | false | — |
| `auto_hide_delay_ms` | int | 0 | 5000 | — | 300 | "Auto-hide delay must be between 0 and 5000 milliseconds." |
| `transparency` | float | 0.0 | 1.0 | — | 0.85 | "Transparency must be between 0.0 and 1.0." |
| `zoom_enabled` | bool | — | — | true, false | true | — |
| `zoom_factor` | float | 1.25 | 1.75 | — | 1.5 | "Zoom factor must be between 1.25 and 1.75." |
| `zoom_range` | int | 1 | 5 | — | 3 | "Zoom range must be between 1 and 5." |
| `show_labels` | bool | — | — | true, false | false | — |
| `label_font_size` | int | 8 | 24 | — | 11 | "Label font size must be between 8 and 24 pixels." |
| `click_to_minimize` | bool | — | — | true, false | true | — |
| `right_click_raises` | bool | — | — | true, false | false | — |
| `bounce_on_launch` | bool | — | — | true, false | true | — |
| `bounce_on_notify` | bool | — | — | true, false | true | — |
| `appearance.background_color` | str | — | — | Valid hex: #RRGGBB | "#1e1e2e" | "Invalid hex color format. Use #RRGGBB." |
| `appearance.border_radius` | int | 5 | 50 | — | 16 | "Border radius must be between 5 and 50 pixels." |
| `appearance.padding` | int | 0 | 32 | — | 8 | "Padding must be between 0 and 32 pixels." |
| `appearance.icon_spacing` | int | 0 | 20 | — | 6 | "Icon spacing must be between 0 and 20 pixels." |
| `multi_monitor` | str | — | — | "all", "primary", "monitor-N" | "all" | "Invalid multi_monitor value." |
| `workspace_awareness` | bool | — | — | true, false | false | — |

## Config File Location and Loading

### File Paths

**User config (read/write):**
```
~/.config/linxdock/config.toml
```

**System config (read-only, optional):**
```
/etc/linxdock/config.toml
```

### Loading Order

1. Start with **defaults** from `DockConfig` dataclass
2. Merge **system config** from `/etc/linxdock/config.toml` (if exists)
3. Merge **user config** from `~/.config/linxdock/config.toml` (if exists)
4. **Validate** all values
5. **Fix invalid** values by resetting to defaults

This allows system administrators to set defaults for all users, while users can override settings in their own config file.

### Config File Watching

linxdock watches the user config file for changes and reloads automatically:

```python
from PyQt6.QtCore import QFileSystemWatcher

class DockWindow(QMainWindow):
    def __init__(self, config: DockConfig):
        super().__init__()
        self.config = config
        
        # Watch config file for changes
        self.config_watcher = QFileSystemWatcher()
        config_path = get_config_path()
        self.config_watcher.addPath(str(config_path))
        self.config_watcher.fileChanged.connect(self.on_config_file_changed)
    
    def on_config_file_changed(self, path: str):
        """Config file changed externally, reload."""
        # Debounce: some editors trigger multiple events
        QTimer.singleShot(500, self.reload_config)
    
    def reload_config(self):
        """Reload configuration from disk."""
        new_config = load_config()
        self.apply_config(new_config)
        logging.info("Configuration reloaded from disk")
```

---

This preferences specification provides complete implementation details for linxdock's configuration system.
