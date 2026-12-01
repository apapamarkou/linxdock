#!/usr/bin/env python3
"""
Test script to demonstrate the window selection fix.

This script simulates the behavior of the window selection menu
to show how the deferred activation works.
"""

import sys
import time
from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtWidgets import QApplication, QMainWindow, QPushButton, QVBoxLayout, QWidget, QLabel


class TestWindow(QMainWindow):
    """Test window to demonstrate the fix"""
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Window Selection Fix Test")
        self.setGeometry(100, 100, 400, 300)
        
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        
        label = QLabel("Click the buttons to test immediate vs deferred execution:")
        layout.addWidget(label)
        
        # Button with immediate execution (old behavior)
        btn_immediate = QPushButton("Immediate Execution (Old)")
        btn_immediate.clicked.connect(self.test_immediate)
        layout.addWidget(btn_immediate)
        
        # Button with deferred execution (new behavior)
        btn_deferred = QPushButton("Deferred Execution (New - 50ms delay)")
        btn_deferred.clicked.connect(self.test_deferred)
        layout.addWidget(btn_deferred)
        
        self.status_label = QLabel("Status: Ready")
        self.status_label.setStyleSheet("padding: 10px; background: #f0f0f0;")
        layout.addWidget(self.status_label)
        
    def test_immediate(self):
        """Simulate old behavior - immediate execution"""
        self.status_label.setText("Status: Button clicked → Action executed immediately")
        print("Immediate: Button clicked")
        self.execute_action("immediate")
        print("Immediate: Button handler finished")
        
    def test_deferred(self):
        """Simulate new behavior - deferred execution"""
        self.status_label.setText("Status: Button clicked → Action deferred (50ms)")
        print("Deferred: Button clicked")
        
        # This simulates the fix: defer the action with QTimer
        QTimer.singleShot(50, lambda: self.execute_action("deferred"))
        
        print("Deferred: Button handler finished (action will execute in 50ms)")
        
    def execute_action(self, mode: str):
        """Simulate window activation"""
        print(f"{mode.capitalize()}: Executing action NOW")
        self.status_label.setText(
            f"Status: Action executed via {mode} mode at {time.time():.3f}"
        )


def main():
    app = QApplication(sys.argv)
    window = TestWindow()
    window.show()
    
    print("\n" + "="*60)
    print("Window Selection Fix Test")
    print("="*60)
    print("\nThis demonstrates the difference between:")
    print("  1. Immediate execution (old behavior)")
    print("  2. Deferred execution (new behavior)")
    print("\nIn the real dock:")
    print("  - Immediate: window activation happens before popup closes")
    print("  - Deferred: popup closes first, THEN window activates")
    print("="*60 + "\n")
    
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
