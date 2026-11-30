"""Icon theme resolution."""

import logging
from pathlib import Path

from PyQt6.QtGui import QIcon

logger = logging.getLogger(__name__)


def get_icon(icon_name: str, size: int = 48) -> QIcon:
    """Get QIcon for icon name or path.

    Args:
        icon_name: Icon name (e.g., "firefox") or absolute path
        size: Icon size hint in pixels

    Returns:
        QIcon (may be null if not found)
    """
    # Try theme lookup
    icon = QIcon.fromTheme(icon_name)
    if not icon.isNull():
        logger.debug(f"Icon '{icon_name}' found in theme")
        return icon

    # Try as absolute path
    if icon_name.startswith("/") and Path(icon_name).exists():
        logger.debug(f"Icon loaded from path: {icon_name}")
        return QIcon(icon_name)

    # Try pixmaps directory
    pixmap_path = Path(f"/usr/share/pixmaps/{icon_name}.png")
    if pixmap_path.exists():
        logger.debug(f"Icon found in pixmaps: {pixmap_path}")
        return QIcon(str(pixmap_path))

    # Fallback to generic icon
    logger.warning(f"Icon '{icon_name}' not found, using fallback")
    return QIcon.fromTheme("application-x-executable")


def get_fallback_icon() -> QIcon:
    """Get generic fallback icon."""
    return QIcon.fromTheme("application-x-executable")
