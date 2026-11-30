"""Preferences dialog."""

import logging

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .config import AppearanceConfig, DockConfig, save_config

logger = logging.getLogger(__name__)


class PreferencesDialog(QDialog):
    """Preferences dialog with 3 tabs."""

    config_changed = pyqtSignal(DockConfig)

    def __init__(self, config: DockConfig, parent=None):
        super().__init__(parent)
        self.config = config
        self.setWindowTitle("linxdock Preferences")
        self.setMinimumWidth(500)
        self.setup_ui()

    def setup_ui(self):
        """Create dialog UI."""
        layout = QVBoxLayout(self)

        # Tab widget
        self.tabs = QTabWidget()
        self.tabs.addTab(self.create_appearance_tab(), "Appearance")
        self.tabs.addTab(self.create_behavior_tab(), "Behavior")
        self.tabs.addTab(self.create_advanced_tab(), "Advanced")
        layout.addWidget(self.tabs)

        # Button box
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.Apply
        )
        button_box.accepted.connect(self.accept_changes)
        button_box.rejected.connect(self.reject)
        button_box.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self.apply_changes)
        layout.addWidget(button_box)

    def create_appearance_tab(self) -> QWidget:
        """Create Appearance tab."""
        tab = QWidget()
        layout = QFormLayout(tab)

        # Icon Size
        icon_size_layout = QHBoxLayout()
        self.icon_size_slider = QSlider(Qt.Orientation.Horizontal)
        self.icon_size_slider.setRange(32, 128)
        self.icon_size_slider.setValue(self.config.icon_size)
        self.icon_size_spinbox = QSpinBox()
        self.icon_size_spinbox.setRange(32, 128)
        self.icon_size_spinbox.setValue(self.config.icon_size)
        # Bidirectional link
        self.icon_size_slider.valueChanged.connect(self.icon_size_spinbox.setValue)
        self.icon_size_spinbox.valueChanged.connect(self.icon_size_slider.setValue)
        icon_size_layout.addWidget(self.icon_size_slider)
        icon_size_layout.addWidget(self.icon_size_spinbox)
        layout.addRow("Icon Size:", icon_size_layout)

        # Transparency
        transparency_layout = QHBoxLayout()
        self.transparency_slider = QSlider(Qt.Orientation.Horizontal)
        self.transparency_slider.setRange(0, 100)
        self.transparency_slider.setValue(int(self.config.transparency * 100))
        self.transparency_label = QLabel(f"{int(self.config.transparency * 100)}%")
        self.transparency_slider.valueChanged.connect(
            lambda v: self.transparency_label.setText(f"{v}%")
        )
        transparency_layout.addWidget(self.transparency_slider)
        transparency_layout.addWidget(self.transparency_label)
        layout.addRow("Transparency:", transparency_layout)

        # Position
        self.position_combo = QComboBox()
        self.position_combo.addItems(["Bottom", "Left", "Right"])
        position_map = {"bottom": 0, "left": 1, "right": 2}
        self.position_combo.setCurrentIndex(position_map.get(self.config.position, 0))
        layout.addRow("Position:", self.position_combo)

        # Background Color
        self.bg_color_button = QPushButton(self.config.appearance.background_color)
        self.bg_color_button.clicked.connect(self.choose_bg_color)
        layout.addRow("Background Color:", self.bg_color_button)

        # Border Radius
        self.border_radius_spinbox = QSpinBox()
        self.border_radius_spinbox.setRange(0, 32)
        self.border_radius_spinbox.setValue(self.config.appearance.border_radius)
        layout.addRow("Border Radius:", self.border_radius_spinbox)

        # Icon Spacing
        self.icon_spacing_spinbox = QSpinBox()
        self.icon_spacing_spinbox.setRange(0, 20)
        self.icon_spacing_spinbox.setValue(self.config.appearance.icon_spacing)
        layout.addRow("Icon Spacing:", self.icon_spacing_spinbox)

        return tab

    def create_behavior_tab(self) -> QWidget:
        """Create Behavior tab."""
        tab = QWidget()
        layout = QFormLayout(tab)

        # Auto-hide
        self.auto_hide_checkbox = QCheckBox()
        self.auto_hide_checkbox.setChecked(self.config.auto_hide)
        layout.addRow("Auto-hide:", self.auto_hide_checkbox)

        # Auto-hide Delay
        self.auto_hide_delay_spinbox = QSpinBox()
        self.auto_hide_delay_spinbox.setRange(0, 5000)
        self.auto_hide_delay_spinbox.setSuffix(" ms")
        self.auto_hide_delay_spinbox.setValue(self.config.auto_hide_delay_ms)
        self.auto_hide_delay_spinbox.setEnabled(self.config.auto_hide)
        self.auto_hide_checkbox.toggled.connect(self.auto_hide_delay_spinbox.setEnabled)
        layout.addRow("Auto-hide Delay:", self.auto_hide_delay_spinbox)

        # Zoom Effect
        self.zoom_enabled_checkbox = QCheckBox()
        self.zoom_enabled_checkbox.setChecked(self.config.zoom_enabled)
        layout.addRow("Zoom Effect:", self.zoom_enabled_checkbox)

        # Zoom Factor
        self.zoom_factor_spinbox = QDoubleSpinBox()
        self.zoom_factor_spinbox.setRange(1.0, 2.5)
        self.zoom_factor_spinbox.setSingleStep(0.1)
        self.zoom_factor_spinbox.setValue(self.config.zoom_factor)
        self.zoom_factor_spinbox.setEnabled(self.config.zoom_enabled)
        self.zoom_enabled_checkbox.toggled.connect(self.zoom_factor_spinbox.setEnabled)
        layout.addRow("Zoom Factor:", self.zoom_factor_spinbox)

        # Zoom Range
        self.zoom_range_spinbox = QSpinBox()
        self.zoom_range_spinbox.setRange(1, 5)
        self.zoom_range_spinbox.setValue(self.config.zoom_range)
        self.zoom_range_spinbox.setEnabled(self.config.zoom_enabled)
        self.zoom_enabled_checkbox.toggled.connect(self.zoom_range_spinbox.setEnabled)
        layout.addRow("Zoom Range:", self.zoom_range_spinbox)

        # Click to Minimize
        self.click_to_minimize_checkbox = QCheckBox()
        self.click_to_minimize_checkbox.setChecked(self.config.click_to_minimize)
        layout.addRow("Click to Minimize:", self.click_to_minimize_checkbox)

        # Bounce on Launch
        self.bounce_on_launch_checkbox = QCheckBox()
        self.bounce_on_launch_checkbox.setChecked(self.config.bounce_on_launch)
        layout.addRow("Bounce on Launch:", self.bounce_on_launch_checkbox)

        # Bounce on Notify
        self.bounce_on_notify_checkbox = QCheckBox()
        self.bounce_on_notify_checkbox.setChecked(self.config.bounce_on_notify)
        layout.addRow("Bounce on Notify:", self.bounce_on_notify_checkbox)

        # Show Labels
        self.show_labels_checkbox = QCheckBox()
        self.show_labels_checkbox.setChecked(self.config.show_labels)
        layout.addRow("Show Labels:", self.show_labels_checkbox)

        # Label Font Size
        self.label_font_size_spinbox = QSpinBox()
        self.label_font_size_spinbox.setRange(8, 24)
        self.label_font_size_spinbox.setValue(self.config.label_font_size)
        self.label_font_size_spinbox.setEnabled(self.config.show_labels)
        self.show_labels_checkbox.toggled.connect(self.label_font_size_spinbox.setEnabled)
        layout.addRow("Label Font Size:", self.label_font_size_spinbox)

        return tab

    def create_advanced_tab(self) -> QWidget:
        """Create Advanced tab."""
        tab = QWidget()
        layout = QFormLayout(tab)

        # Warning label
        warning_label = QLabel("⚠️ Changes in this tab require restart")
        warning_label.setStyleSheet("color: #fab387; font-weight: bold;")  # Catppuccin peach
        layout.addRow(warning_label)

        # Multi-monitor
        self.multi_monitor_combo = QComboBox()
        self.multi_monitor_combo.addItems(["All Monitors", "Primary Only"])
        multi_monitor_map = {"all": 0, "primary": 1}
        self.multi_monitor_combo.setCurrentIndex(
            multi_monitor_map.get(self.config.multi_monitor, 0)
        )
        layout.addRow("Multi-monitor:", self.multi_monitor_combo)

        # Workspace Awareness
        self.workspace_awareness_checkbox = QCheckBox()
        self.workspace_awareness_checkbox.setChecked(self.config.workspace_awareness)
        layout.addRow("Workspace Awareness:", self.workspace_awareness_checkbox)

        # Right-click Raises
        self.right_click_raises_checkbox = QCheckBox()
        self.right_click_raises_checkbox.setChecked(self.config.right_click_raises)
        layout.addRow("Right-click Raises:", self.right_click_raises_checkbox)

        return tab

    def choose_bg_color(self):
        """Open color picker for background color."""
        current_color = QColor(self.config.appearance.background_color)
        color = QColorDialog.getColor(current_color, self, "Choose Background Color")
        if color.isValid():
            self.bg_color_button.setText(color.name())

    def get_config(self) -> DockConfig:
        """Build DockConfig from current widget values."""
        position_map = {0: "bottom", 1: "left", 2: "right"}
        multi_monitor_map = {0: "all", 1: "primary"}

        appearance = AppearanceConfig(
            background_color=self.bg_color_button.text(),
            border_radius=self.border_radius_spinbox.value(),
            padding=self.config.appearance.padding,  # Not exposed in UI
            icon_spacing=self.icon_spacing_spinbox.value(),
        )

        return DockConfig(
            position=position_map[self.position_combo.currentIndex()],
            icon_size=self.icon_size_spinbox.value(),
            auto_hide=self.auto_hide_checkbox.isChecked(),
            auto_hide_delay_ms=self.auto_hide_delay_spinbox.value(),
            transparency=self.transparency_slider.value() / 100.0,
            zoom_enabled=self.zoom_enabled_checkbox.isChecked(),
            zoom_factor=self.zoom_factor_spinbox.value(),
            zoom_range=self.zoom_range_spinbox.value(),
            show_labels=self.show_labels_checkbox.isChecked(),
            label_font_size=self.label_font_size_spinbox.value(),
            click_to_minimize=self.click_to_minimize_checkbox.isChecked(),
            right_click_raises=self.right_click_raises_checkbox.isChecked(),
            bounce_on_launch=self.bounce_on_launch_checkbox.isChecked(),
            bounce_on_notify=self.bounce_on_notify_checkbox.isChecked(),
            appearance=appearance,
            pinned_apps=self.config.pinned_apps,  # Preserve pinned apps
            pinned_folders=self.config.pinned_folders,  # Preserve folders
            multi_monitor=multi_monitor_map[self.multi_monitor_combo.currentIndex()],
            workspace_awareness=self.workspace_awareness_checkbox.isChecked(),
        )

    def apply_changes(self):
        """Apply changes without closing."""
        new_config = self.get_config()
        save_config(new_config)
        self.config_changed.emit(new_config)
        logger.info("Configuration applied")

    def accept_changes(self):
        """Apply changes and close."""
        self.apply_changes()
        self.accept()