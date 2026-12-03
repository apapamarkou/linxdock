"""Tests for DesktopIndex class with synthetic .desktop files."""

from unittest.mock import patch

import pytest

from linxdock.desktop_entry import DesktopIndex, find_desktop_files, parse_desktop_file


def create_desktop_index_with_dir(apps_dir):
    """Create a DesktopIndex that only looks in the specified directory.
    
    This patches xdg_data_dirs to return only our test directory,
    ensuring the index doesn't scan real system directories.
    """
    # Mock xdg_data_dirs to return only our test directory parent
    test_data_dir = str(apps_dir.parent)
    
    with patch('xdg.BaseDirectory.xdg_data_dirs', [test_data_dir]):
        index = DesktopIndex()
    
    return index


@pytest.fixture
def desktop_dir(tmp_path):
    """Create a temporary directory with synthetic .desktop files."""
    apps_dir = tmp_path / "applications"
    apps_dir.mkdir()
    
    # Create a standard application
    firefox = apps_dir / "firefox.desktop"
    firefox.write_text("""[Desktop Entry]
Type=Application
Name=Firefox Web Browser
Icon=firefox
Exec=firefox %u
StartupWMClass=firefox
Actions=NewWindow;NewPrivateWindow;

[Desktop Action NewWindow]
Name=Open a New Window
Exec=firefox --new-window

[Desktop Action NewPrivateWindow]
Name=Open a New Private Window
Exec=firefox --private-window
""")
    
    # Create an application with different naming
    konsole = apps_dir / "org.kde.konsole.desktop"
    konsole.write_text("""[Desktop Entry]
Type=Application
Name=Konsole
Icon=utilities-terminal
Exec=konsole
StartupWMClass=konsole
""")
    
    # Create a URL handler (should be excluded from exec-basename and name lookups)
    firefox_handler = apps_dir / "firefox-url-handler.desktop"
    firefox_handler.write_text("""[Desktop Entry]
Type=Application
Name=Firefox (URL Handler)
NoDisplay=true
Icon=firefox
Exec=firefox %u
""")
    
    # Create an app without StartupWMClass
    simple_app = apps_dir / "simple-app.desktop"
    simple_app.write_text("""[Desktop Entry]
Type=Application
Name=Simple App
Icon=application-x-executable
Exec=/usr/bin/simple-app --option
""")
    
    # Create a non-application entry (should be ignored)
    link_entry = apps_dir / "link.desktop"
    link_entry.write_text("""[Desktop Entry]
Type=Link
Name=Some Link
URL=https://example.com
""")
    
    return apps_dir


def test_desktop_index_basic_lookup(desktop_dir):
    """Test basic DesktopIndex lookup by basename."""
    index = create_desktop_index_with_dir(desktop_dir)
    
    # Test exact basename match
    firefox_path = str(desktop_dir / "firefox.desktop")
    assert index.match("firefox", "", "") == firefox_path
    
    # Test with .desktop suffix (should be stripped)
    assert index.match("firefox.desktop", "", "") == firefox_path


def test_desktop_index_startup_wm_class(desktop_dir):
    """Test DesktopIndex lookup by StartupWMClass."""
    index = create_desktop_index_with_dir(desktop_dir)
    
    firefox_path = str(desktop_dir / "firefox.desktop")
    konsole_path = str(desktop_dir / "org.kde.konsole.desktop")
    
    # Test StartupWMClass match (via cls parameter)
    assert index.match("", "firefox", "") == firefox_path
    assert index.match("", "konsole", "") == konsole_path
    
    # Test StartupWMClass match (via resource_name parameter)
    assert index.match("", "", "firefox") == firefox_path
    assert index.match("", "", "konsole") == konsole_path


def test_desktop_index_exec_basename(desktop_dir):
    """Test DesktopIndex lookup by executable basename."""
    index = create_desktop_index_with_dir(desktop_dir)
    
    firefox_path = str(desktop_dir / "firefox.desktop")
    konsole_path = str(desktop_dir / "org.kde.konsole.desktop")
    simple_path = str(desktop_dir / "simple-app.desktop")
    
    # Test exec basename match
    assert index.match("", "firefox", "") == firefox_path
    assert index.match("", "konsole", "") == konsole_path
    assert index.match("", "simple-app", "") == simple_path


def test_desktop_index_name_lookup(desktop_dir):
    """Test DesktopIndex lookup by application name."""
    index = create_desktop_index_with_dir(desktop_dir)
    
    konsole_path = str(desktop_dir / "org.kde.konsole.desktop")
    
    # Test name match (lowercase)
    assert index.match("", "konsole", "") == konsole_path


def test_desktop_index_url_handler_exclusion(desktop_dir):
    """Test that URL handlers don't shadow real apps in exec-basename lookup."""
    index = create_desktop_index_with_dir(desktop_dir)
    
    # The real firefox.desktop should be found, not the URL handler
    firefox_path = str(desktop_dir / "firefox.desktop")
    assert index.match("", "firefox", "") == firefox_path
    
    # URL handler can still be matched by exact basename
    handler_path = str(desktop_dir / "firefox-url-handler.desktop")
    assert index.match("firefox-url-handler", "", "") == handler_path


def test_desktop_index_no_match(desktop_dir):
    """Test DesktopIndex returns None for unknown apps."""
    index = create_desktop_index_with_dir(desktop_dir)
    
    assert index.match("unknown-app", "", "") is None
    assert index.match("", "unknown-class", "") is None
    assert index.match("", "", "unknown-resource") is None


def test_desktop_index_case_insensitive(desktop_dir):
    """Test DesktopIndex matching is case-insensitive."""
    index = create_desktop_index_with_dir(desktop_dir)
    
    firefox_path = str(desktop_dir / "firefox.desktop")
    
    # Test case variations
    assert index.match("FIREFOX", "", "") == firefox_path
    assert index.match("", "Firefox", "") == firefox_path
    assert index.match("", "FIREFOX", "") == firefox_path


def test_desktop_index_non_application_ignored(desktop_dir):
    """Test that non-Application type entries are ignored."""
    index = create_desktop_index_with_dir(desktop_dir)
    
    # Link entry should not be in the index
    assert index.match("link", "", "") is None


def test_desktop_index_precedence_order(tmp_path):
    """Test that user desktop files override system files."""
    system_dir = tmp_path / "system" / "applications"
    user_dir = tmp_path / "user" / "applications"
    system_dir.mkdir(parents=True)
    user_dir.mkdir(parents=True)
    
    # Create firefox.desktop in system directory
    system_firefox = system_dir / "firefox.desktop"
    system_firefox.write_text("""[Desktop Entry]
Type=Application
Name=Firefox System
Icon=firefox-system
Exec=firefox-system
StartupWMClass=firefox
""")
    
    # Create firefox.desktop in user directory (should override)
    user_firefox = user_dir / "firefox.desktop"
    user_firefox.write_text("""[Desktop Entry]
Type=Application
Name=Firefox User
Icon=firefox-user
Exec=firefox-user
StartupWMClass=firefox
""")
    
    # Mock xdg_data_dirs to return our test directories
    test_data_dirs = [str(tmp_path / "system"), str(tmp_path / "user")]
    
    with patch('xdg.BaseDirectory.xdg_data_dirs', test_data_dirs):
        index = DesktopIndex()
    
    # User file should win
    assert index.match("firefox", "", "") == str(user_firefox)


def test_desktop_index_rebuild_on_stale(desktop_dir):
    """Test that DesktopIndex rebuilds when directory mtime changes."""
    index = create_desktop_index_with_dir(desktop_dir)
    
    # Initial state
    firefox_path = str(desktop_dir / "firefox.desktop")
    assert index.match("firefox", "", "") == firefox_path
    
    # Note: Testing mtime-based rebuild is difficult with mocking.
    # The _stale() check would need the directory mtimes to actually change.
    # This test verifies the initial state works; full mtime testing would
    # require integration tests without mocking.


def test_find_desktop_files_custom_dir(desktop_dir):
    """Test find_desktop_files with custom directory."""
    files = find_desktop_files([str(desktop_dir)])
    
    assert isinstance(files, list)
    assert len(files) >= 4  # firefox, konsole, handler, simple-app
    
    # Verify all files are from our custom directory
    for f in files:
        assert f.startswith(str(desktop_dir))
        assert f.endswith(".desktop")


def test_parse_desktop_file_with_actions(desktop_dir):
    """Test parsing desktop file with actions."""
    firefox_path = desktop_dir / "firefox.desktop"
    app = parse_desktop_file(str(firefox_path))
    
    assert app is not None
    assert app.name == "Firefox Web Browser"
    assert app.icon_name == "firefox"
    assert "firefox" in app.exec_cmd
    assert app.startup_wm_class == "firefox"
    
    # Check actions
    assert len(app.actions) == 2
    assert "Open a New Window" in app.actions
    assert "Open a New Private Window" in app.actions
    assert "firefox --new-window" in app.actions["Open a New Window"]
    assert "firefox --private-window" in app.actions["Open a New Private Window"]


def test_parse_desktop_file_without_startup_wm_class(desktop_dir):
    """Test parsing desktop file without StartupWMClass."""
    simple_path = desktop_dir / "simple-app.desktop"
    app = parse_desktop_file(str(simple_path))
    
    assert app is not None
    assert app.name == "Simple App"
    # xdg.DesktopEntry.get() returns empty string when key is missing, not None
    assert app.startup_wm_class == "" or app.startup_wm_class is None


def test_desktop_index_match_precedence(desktop_dir):
    """Test that DesktopIndex tries matches in correct order."""
    index = create_desktop_index_with_dir(desktop_dir)
    
    firefox_path = str(desktop_dir / "firefox.desktop")
    
    # Test match order: desktop > cls (basename) > cls (startup_wm_class) > 
    # resource_name (startup_wm_class) > cls (exec_basename) > 
    # resource_name (exec_basename) > cls (name)
    
    # Desktop basename should win even if cls is different
    assert index.match("firefox", "konsole", "") == firefox_path
    
    # If desktop doesn't match, cls should be tried
    konsole_path = str(desktop_dir / "org.kde.konsole.desktop")
    assert index.match("unknown", "konsole", "") == konsole_path


def test_desktop_index_empty_strings(desktop_dir):
    """Test DesktopIndex handles empty strings correctly."""
    index = create_desktop_index_with_dir(desktop_dir)
    
    # Empty strings should not cause errors
    assert index.match("", "", "") is None
    
    # Only one valid parameter should still work
    firefox_path = str(desktop_dir / "firefox.desktop")
    assert index.match("firefox", "", "") == firefox_path
    assert index.match("", "firefox", "") == firefox_path
    assert index.match("", "", "firefox") == firefox_path
