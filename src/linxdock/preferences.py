"""Preferences dialog."""

import logging

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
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

# Icon spacing presets as a fraction of icon size
_SPACING_FRACTIONS = {"Tight": 0.05, "Normal": 0.10, "Spacey": 0.15}
_SPACING_LABELS = ["Tight", "Normal", "Spacey"]


def _spacing_to_index(icon_spacing: int, icon_size: int) -> int:
    """Return the combo index whose fraction is closest to the stored spacing."""
    if icon_size <= 0:
        return 1  # Normal
    fraction = icon_spacing / icon_size
    distances = [abs(fraction - _SPACING_FRACTIONS[label]) for label in _SPACING_LABELS]
    return distances.index(min(distances))


class PreferencesDialog(QDialog):
    """Preferences dialog with 3 tabs."""

    config_changed = pyqtSignal(DockConfig)

    def __init__(self, config: DockConfig, parent=None):
        super().__init__(parent)
        self.config = config
        self.setWindowTitle("linxdock Preferences")
        self.setMinimumWidth(500)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(150)
        self._save_timer.timeout.connect(self._do_save)

        self.setup_ui()

    def setup_ui(self):
        """Create dialog UI."""
        layout = QVBoxLayout(self)

        self.tabs = QTabWidget()
        self.tabs.addTab(self.create_appearance_tab(), "Appearance")
        self.tabs.addTab(self.create_behavior_tab(), "Behavior")
        self.tabs.addTab(self.create_advanced_tab(), "Advanced")
        layout.addWidget(self.tabs)

        # Wire all change signals to the debounce scheduler
        self._connect_change_signals()

    def _connect_change_signals(self):
        """Connect every widget's change signal to _schedule_save()."""
        # Appearance tab
        self.icon_size_spinbox.valueChanged.connect(self._schedule_save)
        self.transparency_slider.valueChanged.connect(self._schedule_save)
        self.position_combo.currentIndexChanged.connect(self._schedule_save)
        self.border_radius_slider.valueChanged.connect(self._schedule_save)
        self.icon_spacing_combo.currentIndexChanged.connect(self._schedule_save)

        # Behavior tab
        self.auto_hide_checkbox.toggled.connect(self._schedule_save)
        self.auto_hide_delay_spinbox.valueChanged.connect(self._schedule_save)
        self.zoom_enabled_checkbox.toggled.connect(self._schedule_save)
        self.zoom_factor_slider.valueChanged.connect(self._schedule_save)
        self.show_labels_checkbox.toggled.connect(self._schedule_save)
        self.label_font_size_spinbox.valueChanged.connect(self._schedule_save)
        self.confirm_trash_drop_checkbox.toggled.connect(self._schedule_save)
        self.confirm_folder_drop_checkbox.toggled.connect(self._schedule_save)

        # Advanced tab
        self.multi_monitor_combo.currentIndexChanged.connect(self._schedule_save)
        self.workspace_awareness_checkbox.toggled.connect(self._schedule_save)

    def _schedule_save(self):
        """Restart the 150 ms debounce timer."""
        self._save_timer.start()

    def _do_save(self):
        """Persist config and emit config_changed."""
        new_config = self.get_config()
        save_config(new_config)
        self.config = new_config
        self.config_changed.emit(new_config)
        logger.info("Configuration saved (auto-save)")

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
        # Bidirectional link (only spinbox drives save to avoid double-fire)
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

        # Background Color — swatch button showing the actual color
        self._bg_color = QColor(self.config.appearance.background_color)
        self.bg_color_button = QPushButton()
        self._update_bg_button()
        self.bg_color_button.clicked.connect(self.choose_bg_color)
        layout.addRow("Background Color:", self.bg_color_button)

        # Border Radius — slider 5–50
        border_radius_layout = QHBoxLayout()
        self.border_radius_slider = QSlider(Qt.Orientation.Horizontal)
        self.border_radius_slider.setRange(5, 50)
        self.border_radius_slider.setValue(
            max(5, min(50, self.config.appearance.border_radius))
        )
        self.border_radius_label = QLabel(f"{self.border_radius_slider.value()}px")
        self.border_radius_slider.valueChanged.connect(
            lambda v: self.border_radius_label.setText(f"{v}px")
        )
        border_radius_layout.addWidget(self.border_radius_slider)
        border_radius_layout.addWidget(self.border_radius_label)
        layout.addRow("Border Radius:", border_radius_layout)

        # Icon Spacing — Tight / Normal / Spacey
        self.icon_spacing_combo = QComboBox()
        self.icon_spacing_combo.addItems(_SPACING_LABELS)
        self.icon_spacing_combo.setCurrentIndex(
            _spacing_to_index(
                self.config.appearance.icon_spacing, self.config.icon_size
            )
        )
        layout.addRow("Icon Spacing:", self.icon_spacing_combo)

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

        # Zoom Factor — slider 1.25–1.75 (stored ×100 as int)
        zoom_factor_layout = QHBoxLayout()
        self.zoom_factor_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_factor_slider.setRange(125, 175)
        self.zoom_factor_slider.setValue(int(self.config.zoom_factor * 100))
        self.zoom_factor_label = QLabel(f"{self.config.zoom_factor:.2f}×")
        self.zoom_factor_slider.valueChanged.connect(
            lambda v: self.zoom_factor_label.setText(f"{v / 100:.2f}×")
        )
        zoom_factor_enabled = self.config.zoom_enabled
        self.zoom_factor_slider.setEnabled(zoom_factor_enabled)
        self.zoom_factor_label.setEnabled(zoom_factor_enabled)
        self.zoom_enabled_checkbox.toggled.connect(self.zoom_factor_slider.setEnabled)
        self.zoom_enabled_checkbox.toggled.connect(self.zoom_factor_label.setEnabled)
        zoom_factor_layout.addWidget(self.zoom_factor_slider)
        zoom_factor_layout.addWidget(self.zoom_factor_label)
        layout.addRow("Zoom Factor:", zoom_factor_layout)

        # Show Labels
        self.show_labels_checkbox = QCheckBox()
        self.show_labels_checkbox.setChecked(self.config.show_labels)
        layout.addRow("Show Labels:", self.show_labels_checkbox)

        # Label Font Size
        self.label_font_size_spinbox = QSpinBox()
        self.label_font_size_spinbox.setRange(8, 24)
        self.label_font_size_spinbox.setValue(self.config.label_font_size)
        self.label_font_size_spinbox.setEnabled(self.config.show_labels)
        self.show_labels_checkbox.toggled.connect(
            self.label_font_size_spinbox.setEnabled
        )
        layout.addRow("Label Font Size:", self.label_font_size_spinbox)

        # Confirm before moving to trash
        self.confirm_trash_drop_checkbox = QCheckBox()
        self.confirm_trash_drop_checkbox.setChecked(self.config.confirm_trash_drop)
        layout.addRow(
            "Confirm before moving to trash:", self.confirm_trash_drop_checkbox
        )

        # Confirm before moving into folder
        self.confirm_folder_drop_checkbox = QCheckBox()
        self.confirm_folder_drop_checkbox.setChecked(self.config.confirm_folder_drop)
        layout.addRow(
            "Confirm before moving into folder:", self.confirm_folder_drop_checkbox
        )

        return tab

    def create_advanced_tab(self) -> QWidget:
        """Create Advanced tab."""
        tab = QWidget()
        layout = QFormLayout(tab)

        # Warning label
        warning_label = QLabel("⚠️ Changes in this tab require restart")
        warning_label.setStyleSheet(
            "color: #fab387; font-weight: bold;"
        )  # Catppuccin peach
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

        return tab

    def _update_bg_button(self):
        """Style the background-color button as a plain color swatch with no text."""
        hex_color = self._bg_color.name()
        self.bg_color_button.setText("")
        self.bg_color_button.setStyleSheet(
            f"background-color: {hex_color}; border: 1px solid #555; min-height: 24px;"
        )

    def choose_bg_color(self):
        """Open color picker for background color; save only on accept."""
        color = QColorDialog.getColor(self._bg_color, self, "Choose Background Color")
        if color.isValid():
            self._bg_color = color
            self._update_bg_button()
            self._schedule_save()

    def get_config(self) -> DockConfig:
        """Build DockConfig from current widget values."""
        position_map = {0: "bottom", 1: "left", 2: "right"}
        multi_monitor_map = {0: "all", 1: "primary"}

        icon_size = self.icon_size_spinbox.value()
        spacing_label = _SPACING_LABELS[self.icon_spacing_combo.currentIndex()]
        icon_spacing = round(icon_size * _SPACING_FRACTIONS[spacing_label])

        appearance = AppearanceConfig(
            background_color=self._bg_color.name(),
            border_radius=self.border_radius_slider.value(),
            padding=self.config.appearance.padding,  # Not exposed in UI
            icon_spacing=icon_spacing,
        )

        return DockConfig(
            position=position_map[self.position_combo.currentIndex()],
            icon_size=icon_size,
            auto_hide=self.auto_hide_checkbox.isChecked(),
            auto_hide_delay_ms=self.auto_hide_delay_spinbox.value(),
            transparency=self.transparency_slider.value() / 100.0,
            zoom_enabled=self.zoom_enabled_checkbox.isChecked(),
            zoom_factor=self.zoom_factor_slider.value() / 100.0,
            zoom_range=3,
            show_labels=self.show_labels_checkbox.isChecked(),
            label_font_size=self.label_font_size_spinbox.value(),
            click_to_minimize=self.config.click_to_minimize,
            right_click_raises=self.config.right_click_raises,
            bounce_on_launch=self.config.bounce_on_launch,
            bounce_on_notify=self.config.bounce_on_notify,
            appearance=appearance,
            pinned_apps=self.config.pinned_apps,
            pinned_folders=self.config.pinned_folders,
            pinned_home_folders=self.config.pinned_home_folders,
            home_folder_views=self.config.home_folder_views,
            multi_monitor=multi_monitor_map[self.multi_monitor_combo.currentIndex()],
            workspace_awareness=self.workspace_awareness_checkbox.isChecked(),
            confirm_trash_drop=self.confirm_trash_drop_checkbox.isChecked(),
            confirm_folder_drop=self.confirm_folder_drop_checkbox.isChecked(),
        )
