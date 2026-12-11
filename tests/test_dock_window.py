"""Unit tests for dock_window._set_strut."""

import pytest
from unittest.mock import patch, MagicMock
from PyQt6.QtWidgets import QApplication
from linxdock.dock_window import DockWindow
from linxdock.config import DockConfig


@pytest.fixture(scope="module")
def qt_app():
    """Provide a QApplication for the test session."""
    app = QApplication.instance() or QApplication([])
    yield app
    app.quit()


def test_set_strut_xprop_run_args(qt_app):
    """_set_strut uses subprocess.run with timeout=2 and check=False."""
    config = DockConfig()
    window = DockWindow(config)

    with patch("PyQt6.QtGui.QGuiApplication.platformName", return_value="xcb"):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock()
            window._set_strut(40, MagicMock(x=lambda: 0, width=lambda: 1920))

            mock_run.assert_called_once()
            args, kwargs = mock_run.call_args
            assert args[0][0] == "xprop"
            assert kwargs["timeout"] == 2
            assert kwargs["check"] is False

    window.close()


def test_set_strut_skips_on_non_xcb(qt_app):
    """_set_strut returns early on non-XCB platforms."""
    config = DockConfig()
    window = DockWindow(config)

    with patch("PyQt6.QtGui.QGuiApplication.platformName", return_value="wayland"):
        with patch("subprocess.run") as mock_run:
            window._set_strut(40, MagicMock(x=lambda: 0, width=lambda: 1920))
            mock_run.assert_not_called()

    window.close()
