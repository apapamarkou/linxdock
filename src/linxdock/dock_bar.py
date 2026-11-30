"""Dock bar widget with custom painting."""

import logging
from PyQt6.QtWidgets import QWidget, QHBoxLayout, QLabel
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPainter, QColor, QPen, QBrush
from .config import DockConfig


class DockBar(QWidget):
    """Central dock bar widget."""
    
    def __init__(self, parent, config: DockConfig):
        super().__init__(parent)
        self.config = config
        self.setObjectName("DockBar")
        self.setup_layout()
    
    def setup_layout(self):
        """Create layout and add placeholder."""
        # Horizontal layout for bottom dock (will change for left/right later)
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(
            self.config.appearance.padding,
            self.config.appearance.padding,
            self.config.appearance.padding,
            self.config.appearance.padding
        )
        self.layout.setSpacing(self.config.appearance.icon_spacing)
        
        # Placeholder label
        self.placeholder = QLabel("linxdock v0.1.0")
        self.placeholder.setStyleSheet("color: white; font-size: 14px;")
        self.placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.layout.addWidget(self.placeholder)
        
        logging.info("Dock bar layout created")
    
    def paintEvent(self, event):
        """Custom paint: rounded rectangle background."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Background color with transparency
        bg_color = QColor(self.config.appearance.background_color)
        bg_color.setAlpha(int(self.config.transparency * 255))
        
        # Border color
        border_color = QColor(255, 255, 255, 30)
        
        # Draw rounded rectangle
        painter.setPen(QPen(border_color, 1))
        painter.setBrush(QBrush(bg_color))
        painter.drawRoundedRect(
            self.rect(),
            self.config.appearance.border_radius,
            self.config.appearance.border_radius
        )