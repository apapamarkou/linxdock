"""Animation helpers for dock effects."""

import logging
import math

from PyQt6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QSequentialAnimationGroup,
)
from PyQt6.QtWidgets import QWidget

logger = logging.getLogger(__name__)


def create_bounce_animation(widget: QWidget, height: int = 20) -> QSequentialAnimationGroup:
    """Create bounce animation (3 bounces with decreasing height).

    Args:
        widget: Widget to animate
        height: Initial bounce height in pixels

    Returns:
        QSequentialAnimationGroup ready to start
    """
    group = QSequentialAnimationGroup()

    original_pos = widget.pos()

    # First bounce (full height)
    bounce1_up = QPropertyAnimation(widget, b"pos")
    bounce1_up.setDuration(100)
    bounce1_up.setStartValue(original_pos)
    bounce1_up.setEndValue(QPoint(original_pos.x(), original_pos.y() - height))
    bounce1_up.setEasingCurve(QEasingCurve.Type.OutQuad)

    bounce1_down = QPropertyAnimation(widget, b"pos")
    bounce1_down.setDuration(100)
    bounce1_down.setStartValue(QPoint(original_pos.x(), original_pos.y() - height))
    bounce1_down.setEndValue(original_pos)
    bounce1_down.setEasingCurve(QEasingCurve.Type.InQuad)

    # Second bounce (2/3 height)
    bounce2_up = QPropertyAnimation(widget, b"pos")
    bounce2_up.setDuration(80)
    bounce2_up.setStartValue(original_pos)
    bounce2_up.setEndValue(QPoint(original_pos.x(), original_pos.y() - int(height * 0.67)))
    bounce2_up.setEasingCurve(QEasingCurve.Type.OutQuad)

    bounce2_down = QPropertyAnimation(widget, b"pos")
    bounce2_down.setDuration(80)
    bounce2_down.setStartValue(QPoint(original_pos.x(), original_pos.y() - int(height * 0.67)))
    bounce2_down.setEndValue(original_pos)
    bounce2_down.setEasingCurve(QEasingCurve.Type.InQuad)

    # Third bounce (1/3 height)
    bounce3_up = QPropertyAnimation(widget, b"pos")
    bounce3_up.setDuration(60)
    bounce3_up.setStartValue(original_pos)
    bounce3_up.setEndValue(QPoint(original_pos.x(), original_pos.y() - int(height * 0.33)))
    bounce3_up.setEasingCurve(QEasingCurve.Type.OutQuad)

    bounce3_down = QPropertyAnimation(widget, b"pos")
    bounce3_down.setDuration(60)
    bounce3_down.setStartValue(QPoint(original_pos.x(), original_pos.y() - int(height * 0.33)))
    bounce3_down.setEndValue(original_pos)
    bounce3_down.setEasingCurve(QEasingCurve.Type.InQuad)

    # Add all to sequence
    group.addAnimation(bounce1_up)
    group.addAnimation(bounce1_down)
    group.addAnimation(bounce2_up)
    group.addAnimation(bounce2_down)
    group.addAnimation(bounce3_up)
    group.addAnimation(bounce3_down)

    logger.debug(f"Created bounce animation for {widget.objectName()}")
    return group


def create_zoom_animation(widget: QWidget, target_scale: float) -> QPropertyAnimation:
    """Create smooth zoom animation for icon.

    Args:
        widget: Widget to animate
        target_scale: Target scale factor (1.0 = normal, 1.5 = 50% larger)

    Returns:
        QPropertyAnimation ready to start
    """
    animation = QPropertyAnimation(widget, b"geometry")
    animation.setDuration(150)
    animation.setEasingCurve(QEasingCurve.Type.OutCubic)

    # Will be set by caller based on target_scale
    logger.debug(f"Created zoom animation for {widget.objectName()} to scale {target_scale}")
    return animation


def create_slide_animation(widget: QWidget, end_pos: QPoint) -> QPropertyAnimation:
    """Create slide animation to move widget.

    Args:
        widget: Widget to animate
        end_pos: Target position

    Returns:
        QPropertyAnimation ready to start
    """
    animation = QPropertyAnimation(widget, b"pos")
    animation.setDuration(200)
    animation.setStartValue(widget.pos())
    animation.setEndValue(end_pos)
    animation.setEasingCurve(QEasingCurve.Type.OutQuad)

    logger.debug(f"Created slide animation for {widget.objectName()}")
    return animation


def create_fade_animation(widget: QWidget, end_opacity: float) -> QPropertyAnimation:
    """Create fade animation.

    Args:
        widget: Widget to animate
        end_opacity: Target opacity (0.0 = transparent, 1.0 = opaque)

    Returns:
        QPropertyAnimation ready to start
    """
    animation = QPropertyAnimation(widget, b"windowOpacity")
    animation.setDuration(200)
    animation.setStartValue(widget.windowOpacity())
    animation.setEndValue(end_opacity)
    animation.setEasingCurve(QEasingCurve.Type.Linear)

    logger.debug(f"Created fade animation for {widget.objectName()} to opacity {end_opacity}")
    return animation


def compute_zoom_scale(
    cursor_x: float,
    icon_center_x: float,
    zoom_factor: float,
    zoom_range: int,
    icon_spacing: int,
    icon_size: int,
) -> float:
    """Compute zoom scale using Gaussian curve.

    Args:
        cursor_x: Cursor X position
        icon_center_x: Icon center X position
        zoom_factor: Maximum zoom factor (e.g., 1.5)
        zoom_range: Number of icons affected (1-5)
        icon_spacing: Spacing between icons
        icon_size: Base icon size

    Returns:
        Scale factor between 1.0 and zoom_factor
    """
    distance = abs(cursor_x - icon_center_x)

    # Effective range based on icon size and zoom range
    effective_range = (icon_size + icon_spacing) * zoom_range

    # Gaussian function: scale = 1 + (zoom_factor - 1) * exp(-(distance^2) / (2 * sigma^2))
    sigma = effective_range / 3  # 3-sigma rule

    if sigma == 0:
        return 1.0

    gaussian = math.exp(-(distance ** 2) / (2 * sigma ** 2))
    scale = 1.0 + (zoom_factor - 1.0) * gaussian

    return scale