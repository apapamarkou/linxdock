"""Tests for desktop_entry module."""

from linxdock.desktop_entry import find_desktop_files, parse_desktop_file


def test_parse_firefox_desktop():
    """Test parsing Firefox desktop file."""
    app = parse_desktop_file("/usr/share/applications/firefox.desktop")
    assert app is not None
    assert "Firefox" in app.name
    assert app.icon_name == "firefox"
    assert "firefox" in app.exec_cmd.lower()


def test_parse_nonexistent_file():
    """Test parsing non-existent file returns None."""
    app = parse_desktop_file("/nonexistent/path.desktop")
    assert app is None


def test_parse_konsole_desktop():
    """Test parsing Konsole desktop file."""
    app = parse_desktop_file("/usr/share/applications/org.kde.konsole.desktop")
    assert app is not None
    assert "Konsole" in app.name
    # Icon name may be generic like "utilities-terminal"
    assert app.icon_name is not None


def test_find_desktop_files():
    """Test finding desktop files in standard directories."""
    files = find_desktop_files()
    assert isinstance(files, list)
    assert len(files) > 0
    # Check that firefox is in the list
    assert any("firefox.desktop" in f for f in files)


def test_find_desktop_files_custom_dir():
    """Test finding desktop files in custom directory."""
    files = find_desktop_files(["/usr/share/applications"])
    assert isinstance(files, list)
    assert len(files) > 0
    # All files should be in the specified directory
    for f in files:
        assert f.startswith("/usr/share/applications/")
