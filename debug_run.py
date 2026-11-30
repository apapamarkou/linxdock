#!/usr/bin/env python3
"""Debug script to diagnose dock visibility issues."""

import sys
import logging
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QTimer

# Setup logging to see all messages
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

logger = logging.getLogger(__name__)

# Import dock components
from src.linxdock.config import load_config
from src.linxdock.dock_window import DockWindow

def main():
    logger.info("=" * 60)
    logger.info("LINXDOCK DEBUG MODE")
    logger.info("=" * 60)
    
    # Check display
    logger.info(f"DISPLAY environment: {sys.platform}")
    
    # Load config
    config = load_config()
    logger.info(f"Config loaded: {config}")
    
    # Create Qt app
    app = QApplication(sys.argv)
    logger.info(f"QApplication created")
    
    # Get screen info
    screen = app.primaryScreen()
    if screen:
        geometry = screen.geometry()
        logger.info(f"Primary screen: {geometry.width()}x{geometry.height()} at ({geometry.x()}, {geometry.y()})")
    else:
        logger.error("No screen found!")
    
    # Create dock window
    logger.info("Creating dock window...")
    dock_window = DockWindow(config)
    
    # Log window state
    logger.info(f"Window geometry: {dock_window.geometry()}")
    logger.info(f"Window visible: {dock_window.isVisible()}")
    logger.info(f"Window flags: {dock_window.windowFlags()}")
    logger.info(f"Window opacity: {dock_window.windowOpacity()}")
    
    # Show window
    logger.info("Calling show()...")
    dock_window.show()
    
    # Check visibility after show
    QTimer.singleShot(100, lambda: logger.info(f"After 100ms - Window visible: {dock_window.isVisible()}, geometry: {dock_window.geometry()}"))
    
    # Force raise and activate
    dock_window.raise_()
    dock_window.activateWindow()
    
    logger.info("Entering event loop...")
    logger.info("If you see this but no dock, check:")
    logger.info("  1. Window manager compatibility")
    logger.info("  2. Compositor settings")
    logger.info("  3. Transparency support")
    logger.info("=" * 60)
    
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
