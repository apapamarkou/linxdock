"""linxdock entry point."""

import sys
import logging
from PyQt6.QtWidgets import QApplication
from .config import load_config
from .dock_window import DockWindow


def setup_logging():
    """Configure logging."""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(sys.stdout)
        ]
    )


def main():
    """Main entry point."""
    setup_logging()
    logging.info("Starting linxdock v0.1.0")
    
    # Load configuration
    config = load_config()
    logging.info(f"Configuration loaded: position={config.position}, icon_size={config.icon_size}")
    
    # Create Qt application
    app = QApplication(sys.argv)
    app.setApplicationName("linxdock")
    app.setOrganizationName("linxdock")
    
    # Create dock window
    dock_window = DockWindow(config)
    dock_window.show()
    
    logging.info("Dock window shown, entering event loop")
    
    # Run event loop
    sys.exit(app.exec())


if __name__ == "__main__":
    main()