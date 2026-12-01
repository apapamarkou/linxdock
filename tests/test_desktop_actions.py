"""Tests for desktop entry action parsing."""

import tempfile
from pathlib import Path

from linxdock.desktop_entry import parse_desktop_file


def test_desktop_actions_parsing():
    """Test that desktop actions are correctly parsed from desktop files."""
    # Create a temporary desktop file with actions
    desktop_content = """[Desktop Entry]
Version=1.0
Type=Application
Name=Test Browser
Comment=Test browser with actions
Icon=web-browser
Exec=test-browser %U
Actions=NewWindow;NewPrivateWindow;

[Desktop Action NewWindow]
Name=New Window
Exec=test-browser --new-window

[Desktop Action NewPrivateWindow]
Name=New Private Window
Exec=test-browser --private-window
"""
    
    with tempfile.NamedTemporaryFile(mode='w', suffix='.desktop', delete=False) as f:
        f.write(desktop_content)
        desktop_path = f.name
    
    try:
        # Parse the desktop file
        app = parse_desktop_file(desktop_path)
        
        # Verify basic fields
        assert app is not None, "Failed to parse desktop file"
        assert app.name == "Test Browser"
        assert app.exec_cmd == "test-browser %U"
        
        # Verify actions were parsed
        assert app.actions is not None, "Actions dict is None"
        assert len(app.actions) == 2, f"Expected 2 actions, got {len(app.actions)}"
        
        # Verify action details
        assert "New Window" in app.actions, "Missing 'New Window' action"
        assert "New Private Window" in app.actions, "Missing 'New Private Window' action"
        
        assert app.actions["New Window"] == "test-browser --new-window"
        assert app.actions["New Private Window"] == "test-browser --private-window"
        
    finally:
        # Clean up temp file
        Path(desktop_path).unlink(missing_ok=True)


def test_desktop_no_actions():
    """Test parsing desktop file without actions."""
    desktop_content = """[Desktop Entry]
Version=1.0
Type=Application
Name=Simple App
Exec=simple-app
"""
    
    with tempfile.NamedTemporaryFile(mode='w', suffix='.desktop', delete=False) as f:
        f.write(desktop_content)
        desktop_path = f.name
    
    try:
        app = parse_desktop_file(desktop_path)
        assert app is not None
        assert app.name == "Simple App"
        assert len(app.actions) == 0, "Should have no actions"
    finally:
        Path(desktop_path).unlink(missing_ok=True)


def test_desktop_actions_without_name():
    """Test that actions without Name field fall back to action key."""
    desktop_content = """[Desktop Entry]
Version=1.0
Type=Application
Name=Test App
Exec=test-app
Actions=ActionKey;

[Desktop Action ActionKey]
Exec=test-app --action
"""
    
    with tempfile.NamedTemporaryFile(mode='w', suffix='.desktop', delete=False) as f:
        f.write(desktop_content)
        desktop_path = f.name
    
    try:
        app = parse_desktop_file(desktop_path)
        assert app is not None
        # Should use the action key as the display name when Name is missing
        assert "ActionKey" in app.actions
        assert app.actions["ActionKey"] == "test-app --action"
    finally:
        Path(desktop_path).unlink(missing_ok=True)
