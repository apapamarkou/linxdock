#!/usr/bin/env python3
"""Simple test to verify Qt window can be shown."""

import sys
from PyQt6.QtWidgets import QApplication, QMainWindow, QLabel
from PyQt6.QtCore import Qt

def main():
    app = QApplication(sys.argv)
    
    # Create simple window
    window = QMainWindow()
    window.setWindowTitle("Test Window")
    window.setGeometry(100, 100, 400, 100)
    
    label = QLabel("If you see this, Qt is working!")
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    window.setCentralWidget(label)
    
    window.show()
    print("Window should be visible now. Press Ctrl+C to quit.")
    
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
