#!/usr/bin/env python3
"""Minimal test for dock display."""

import sys
print("Starting minimal test...", flush=True)

try:
    from PyQt6.QtWidgets import QApplication, QWidget
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QPainter, QColor
    print("PyQt6 imported successfully", flush=True)
    
    class SimpleWidget(QWidget):
        def __init__(self):
            super().__init__()
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint |
                Qt.WindowType.WindowStaysOnTopHint
            )
            self.setGeometry(100, 100, 400, 80)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            print(f"Widget created: {self.geometry()}", flush=True)
        
        def paintEvent(self, event):
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.fillRect(self.rect(), QColor(30, 30, 46, 200))
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "LINXDOCK TEST - You should see this!")
    
    app = QApplication(sys.argv)
    print("QApplication created", flush=True)
    
    widget = SimpleWidget()
    widget.show()
    widget.raise_()
    widget.activateWindow()
    print(f"Widget shown, visible={widget.isVisible()}", flush=True)
    
    print("Starting event loop...", flush=True)
    sys.exit(app.exec())
    
except Exception as e:
    print(f"ERROR: {e}", flush=True)
    import traceback
    traceback.print_exc()
    sys.exit(1)
