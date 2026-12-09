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

# Total duration of the poof animation in milliseconds.
POOF_DURATION_MS = 420

logger = logging.getLogger(__name__)


def create_bounce_animation(
    widget: QWidget, height: int = 20
) -> QSequentialAnimationGroup:
    """Create bounce animation (3 bounces with decreasing height).

    Animates the float property "bounceOffset" on the widget (pyqtProperty),
    which the parent DockBar reads while painting so the bounce is visible
    even though the icon widget itself is only a hit-test area.

    Args:
        widget: Widget to animate (must expose a "bounceOffset" float property)
        height: Initial bounce height in pixels

    Returns:
        QSequentialAnimationGroup ready to start
    """
    group = QSequentialAnimationGroup()

    def _leg(up_height: int, up_ms: int, down_ms: int):
        """Build one up/down bounce leg, starting from rest (offset 0)."""
        up = QPropertyAnimation(widget, b"bounceOffset")
        up.setDuration(up_ms)
        up.setStartValue(0.0)
        up.setEndValue(float(up_height))
        up.setEasingCurve(QEasingCurve.Type.OutQuad)

        down = QPropertyAnimation(widget, b"bounceOffset")
        down.setDuration(down_ms)
        down.setStartValue(float(up_height))
        down.setEndValue(0.0)
        down.setEasingCurve(QEasingCurve.Type.InQuad)
        return up, down

    # First bounce (full height, slower)
    b1u, b1d = _leg(height, 250, 250)
    # Second bounce (2/3 height)
    b2u, b2d = _leg(int(height * 0.67), 200, 200)
    # Third bounce (1/3 height)
    b3u, b3d = _leg(int(height * 0.33), 150, 150)

    # Add all to sequence
    group.addAnimation(b1u)
    group.addAnimation(b1d)
    group.addAnimation(b2u)
    group.addAnimation(b2d)
    group.addAnimation(b3u)
    group.addAnimation(b3d)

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
    logger.debug(
        f"Created zoom animation for {widget.objectName()} to scale {target_scale}"
    )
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

    logger.debug(
        f"Created fade animation for {widget.objectName()} to opacity {end_opacity}"
    )
    return animation


def create_poof_animation(widget: QWidget) -> QPropertyAnimation:
    """Create a macOS-style 'poof' animation for icon removal.

    Animates the ``poofProgress`` float property (0.0 → 1.0) on *widget*.
    The DockBar reads this value during ``paintEvent`` to draw the icon at
    an expanding scale with decreasing opacity, reproducing the classic
    macOS dock-removal smoke-puff effect.

    Args:
        widget: AppIcon that exposes a ``poofProgress`` pyqtProperty(float).

    Returns:
        QPropertyAnimation ready to start (not yet started).
    """
    anim = QPropertyAnimation(widget, b"poofProgress")
    anim.setDuration(POOF_DURATION_MS)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    logger.debug(f"Created poof animation for {widget.objectName()}")
    return anim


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

    gaussian = math.exp(-(distance**2) / (2 * sigma**2))
    scale = 1.0 + (zoom_factor - 1.0) * gaussian

    return scale
