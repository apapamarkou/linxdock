"""Tests for DockBar widget."""

from unittest.mock import Mock, patch

import pytest
from PyQt6.QtWidgets import QApplication

from linxdock.config import AppearanceConfig, DockConfig
from linxdock.desktop_entry import AppEntry
from linxdock.dock_bar import DockBar, SeparatorIcon


@pytest.fixture
def qapp():
    """Create QApplication instance for tests."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


@pytest.fixture
def mock_parse_desktop():
    """Mock parse_desktop_file to avoid file system access."""
    with patch('linxdock.dock_bar.parse_desktop_file') as mock:
        # Return None by default (file not found)
        mock.return_value = None
        yield mock


@pytest.fixture
def config():
    """Return a standard test configuration."""
    return DockConfig(
        position="bottom",
        icon_size=48,
        zoom_enabled=True,
        zoom_factor=1.5,
        zoom_range=3,
        appearance=AppearanceConfig(
            padding=8,
            icon_spacing=6,
        ),
        pinned_apps=[]
    )


@pytest.fixture
def config_vertical():
    """Return a vertical (left) test configuration."""
    return DockConfig(
        position="left",
        icon_size=48,
        zoom_enabled=True,
        zoom_factor=1.5,
        zoom_range=3,
        appearance=AppearanceConfig(
            padding=8,
            icon_spacing=6,
        ),
        pinned_apps=[]
    )


@pytest.fixture
def sample_app():
    """Create a sample AppEntry for testing."""
    return AppEntry(
        desktop_path="/test/app.desktop",
        name="Test App",
        icon_name="application-x-executable",
        icon_path=None,
        exec_cmd="/usr/bin/test-app",
        is_pinned=True
    )


@pytest.fixture
def dock_bar(qapp, config, mock_parse_desktop):
    """Create a DockBar instance for testing."""
    bar = DockBar(None, config)  # Pass None as parent for testing
    yield bar
    bar.deleteLater()


def test_separator_icon_initialization(qapp):
    """Test SeparatorIcon can be created."""
    sep = SeparatorIcon()
    assert sep is not None
    sep.deleteLater()


def test_dock_bar_initialization(qapp, config, mock_parse_desktop):
    """Test DockBar initialization."""
    bar = DockBar(None, config)
    
    assert bar.config == config
    assert bar.is_vertical is False
    assert len(bar._icon_slots()) == 0  # No pinned apps
    
    bar.deleteLater()


def test_dock_bar_vertical_initialization(qapp, config_vertical, mock_parse_desktop):
    """Test DockBar initialization in vertical mode."""
    bar = DockBar(None, config_vertical)
    
    assert bar.config == config_vertical
    assert bar.is_vertical is True
    
    bar.deleteLater()


def test_panel_height_calculation(dock_bar):
    """Test panel height calculation."""
    # panel_h = icon_size + 2*padding (no zoom_overflow included in panel_h)
    expected_height = 48 + 2*8  # 48 + 16 = 64
    
    assert dock_bar.panel_h == expected_height


def test_zoom_overflow_calculation(dock_bar):
    """Test zoom overflow calculation."""
    # zoom_overflow = icon_size * (zoom_factor - 1.0) + 8
    expected = int(48 * (1.5 - 1.0)) + 8  # 24 + 8 = 32
    assert dock_bar.zoom_overflow == expected


def test_load_icons_empty(dock_bar):
    """Test load_icons with no pinned apps."""
    dock_bar.load_icons()
    
    slots = dock_bar._icon_slots()
    assert len(slots) == 0


def test_load_icons_with_missing_file(dock_bar, mock_parse_desktop):
    """Test load_icons skips missing desktop files without crash."""
    dock_bar.config.pinned_apps = ["/nonexistent/app.desktop"]
    
    # Should not crash
    dock_bar.load_icons()
    
    # Should have no icons since the file doesn't exist
    slots = dock_bar._icon_slots()
    assert len(slots) == 0


def test_load_icons_with_separator(dock_bar, mock_parse_desktop):
    """Test load_icons handles separator tokens."""
    dock_bar.config.pinned_apps = ["::separator::"]
    
    dock_bar.load_icons()
    
    # Separators are now auto-inserted, not stored in pinned_icons
    # load_icons skips separator tokens
    assert len(dock_bar.pinned_icons) == 0


def test_pin_app_adds_to_config(dock_bar, tmp_path):
    """Test pin_app adds desktop path to config."""
    desktop_path = tmp_path / "app.desktop"
    desktop_path.write_text("[Desktop Entry]\nType=Application\nName=Test\n")
    
    with patch('linxdock.dock_bar.parse_desktop_file') as mock_parse:
        mock_app = Mock()
        mock_app.is_pinned = False
        mock_app.icon_name = "test-icon"
        mock_parse.return_value = mock_app
        
        with patch('linxdock.config.save_config'), \
             patch('linxdock.dock_bar.AppIcon'):
            dock_bar.pin_app(str(desktop_path))
    
    assert str(desktop_path) in dock_bar.config.pinned_apps


def test_pin_app_at_index(dock_bar, tmp_path):
    """Test pin_app inserts at specified index."""
    app1 = tmp_path / "app1.desktop"
    app1.write_text("[Desktop Entry]\nType=Application\nName=App1\n")
    app2 = tmp_path / "app2.desktop"
    app2.write_text("[Desktop Entry]\nType=Application\nName=App2\n")
    app3 = tmp_path / "app3.desktop"
    app3.write_text("[Desktop Entry]\nType=Application\nName=App3\n")
    
    with patch('linxdock.dock_bar.parse_desktop_file') as mock_parse:
        mock_app = Mock()
        mock_app.icon_name = "test-icon"
        mock_parse.return_value = mock_app
        
        with patch('linxdock.config.save_config'), \
             patch('linxdock.dock_bar.AppIcon'):
            dock_bar.config.pinned_apps = [str(app1), str(app3)]
            dock_bar.pin_app(str(app2), index=1)
    
    assert dock_bar.config.pinned_apps == [str(app1), str(app2), str(app3)]


def test_unpin_app_removes_from_config(dock_bar):
    """Test unpin_app removes desktop path from config."""
    desktop_path = "/test/app.desktop"
    dock_bar.config.pinned_apps = [desktop_path]
    
    dock_bar.unpin_app(desktop_path)
    
    assert desktop_path not in dock_bar.config.pinned_apps


def test_add_separator_appends(dock_bar):
    """Test add_separator appends separator token."""
    dock_bar.add_separator()
    
    assert "::separator::" in dock_bar.config.pinned_apps


def test_add_separator_at_index(dock_bar):
    """Test add_separator inserts at specified index."""
    dock_bar.config.pinned_apps = ["/app1.desktop", "/app2.desktop"]
    dock_bar.add_separator(index=1)
    
    assert dock_bar.config.pinned_apps == ["/app1.desktop", "::separator::", "/app2.desktop"]


def test_update_running_apps_empty(dock_bar):
    """Test update_running_apps with no apps."""
    dock_bar.update_running_apps({})
    # Should not crash


def test_update_running_apps_with_apps(dock_bar):
    """Test update_running_apps updates running state."""
    # Create mock icon with app_entry
    mock_icon = Mock()
    mock_icon.app_entry = Mock()
    mock_icon.app_entry.desktop_path = "/test/app.desktop"
    mock_icon.app_entry.is_running = False
    mock_icon.app_entry.window_ids = []
    mock_icon.app_entry.window_titles = {}
    
    dock_bar.pinned_icons = [mock_icon]
    
    # Update with running app (format: list of (window_id, title) tuples)
    running_apps = {
        "/test/app.desktop": [("window-id-1", "Title 1"), ("window-id-2", "Title 2")]
    }
    
    dock_bar.update_running_apps(running_apps)
    
    # Verify icon was updated
    assert mock_icon.app_entry.is_running is True
    assert mock_icon.app_entry.window_ids == ["window-id-1", "window-id-2"]


def test_apply_config_updates_config(dock_bar):
    """Test apply_config updates internal config reference."""
    new_config = DockConfig(
        position="top",
        icon_size=64,
        zoom_enabled=False
    )
    
    dock_bar.apply_config(new_config)
    
    assert dock_bar.config == new_config
    assert dock_bar.config.position == "top"
    assert dock_bar.config.icon_size == 64


def test_apply_config_rebuilds(dock_bar):
    """Test apply_config triggers rebuild."""
    new_config = DockConfig(position="top")
    
    with patch.object(dock_bar, '_rebuild') as mock_rebuild:
        dock_bar.apply_config(new_config)
        mock_rebuild.assert_called_once()


def test_size_hint_horizontal(dock_bar):
    """Test sizeHint for horizontal dock."""
    dock_bar.config.position = "bottom"
    
    # Mock layout to return predictable values
    with patch.object(dock_bar, '_compute_layout') as mock_layout:
        mock_layout.return_value = (400, [], None, None, {})
        
        size = dock_bar.sizeHint()
        assert size.width() > 0
        # sizeHint returns panel_h + zoom_overflow
        assert size.height() == dock_bar.panel_h + dock_bar.zoom_overflow


def test_size_hint_vertical(dock_bar):
    """Test sizeHint for vertical dock."""
    dock_bar.config.position = "left"
    dock_bar.is_vertical = True
    
    # Mock layout to return predictable values
    with patch.object(dock_bar, '_compute_layout') as mock_layout:
        mock_layout.return_value = (400, [], None, None, {})
        
        size = dock_bar.sizeHint()
        assert size.height() > 0
        # sizeHint returns panel_h + zoom_overflow for width in vertical mode
        assert size.width() == dock_bar.panel_h + dock_bar.zoom_overflow


def test_compute_layout_empty(dock_bar):
    """Test _compute_layout with no icons."""
    scales = []
    panel_w, centers, _ghost_slot_pos, _ghost_prev_slot_pos, _slot_map = dock_bar._compute_layout(scales)
    
    assert len(centers) == 0
    assert panel_w > 0  # Should still have padding


def test_compute_layout_single_icon(dock_bar):
    """Test _compute_layout with one icon."""
    # Add a mock icon to pinned_icons (not icon_map)
    mock_icon = Mock()
    mock_icon.app_entry = Mock()
    mock_icon.app_entry.desktop_path = "/test/app.desktop"
    dock_bar.pinned_icons = [mock_icon]
    
    scales = [1.0]
    panel_w, centers, _ghost_slot_pos, _ghost_prev_slot_pos, _slot_map = dock_bar._compute_layout(scales)
    
    assert len(centers) == 1
    assert panel_w > 0


def test_compute_layout_vertical_empty(dock_bar):
    """Test _compute_layout_vertical with no icons."""
    scales = []
    panel_h, centers, _ghost_slot_pos, _ghost_prev_slot_pos, _slot_map = dock_bar._compute_layout_vertical(scales)
    
    assert len(centers) == 0
    assert panel_h > 0  # Should still have padding


def test_reorder_pinned_app(dock_bar):
    """Test reorder_pinned_app moves app to new index."""
    dock_bar.config.pinned_apps = ["/app1.desktop", "/app2.desktop", "/app3.desktop"]
    
    dock_bar.reorder_pinned_app("/app3.desktop", 0)
    
    assert dock_bar.config.pinned_apps == ["/app3.desktop", "/app1.desktop", "/app2.desktop"]


def test_reorder_pinned_app_nonexistent(dock_bar):
    """Test reorder_pinned_app with non-existent app does nothing."""
    original = ["/app1.desktop", "/app2.desktop"]
    dock_bar.config.pinned_apps = original.copy()
    
    dock_bar.reorder_pinned_app("/nonexistent.desktop", 0)
    
    assert dock_bar.config.pinned_apps == original


def test_handle_set_badge(dock_bar):
    """Test handle_set_badge updates badge count."""
    mock_icon = Mock()
    mock_icon.app_entry = Mock()
    mock_icon.app_entry.desktop_path = "/test/app.desktop"
    mock_icon.badge_count = 0
    
    dock_bar.pinned_icons = [mock_icon]
    
    dock_bar.handle_set_badge("/test/app.desktop", 5)
    
    # handle_set_badge directly sets badge_count, not via a method
    assert mock_icon.badge_count == 5
    assert mock_icon.app_entry.badge_count == 5


def test_handle_set_progress(dock_bar):
    """Test handle_set_progress updates progress."""
    mock_icon = Mock()
    mock_icon.app_entry = Mock()
    mock_icon.app_entry.desktop_path = "/test/app.desktop"
    mock_icon.progress = 0.0
    
    dock_bar.pinned_icons = [mock_icon]
    
    dock_bar.handle_set_progress("/test/app.desktop", 0.75)
    
    # handle_set_progress directly sets progress, not via a method
    assert mock_icon.progress == 0.75
    assert mock_icon.app_entry.progress == 0.75


def test_handle_bounce_app(dock_bar):
    """Test handle_bounce_app starts bounce animation."""
    mock_icon = Mock()
    mock_icon.app_entry = Mock()
    mock_icon.app_entry.desktop_path = "/test/app.desktop"
    
    dock_bar.pinned_icons = [mock_icon]
    
    dock_bar.handle_bounce_app("/test/app.desktop")
    
    mock_icon.start_bounce.assert_called_once()


def test_add_folder_creates_folder(dock_bar):
    """Test add_folder creates folder in config."""
    folder_name = "Development"
    children = ["/app1.desktop", "/app2.desktop"]
    
    dock_bar.add_folder(folder_name, children)
    
    assert folder_name in dock_bar.config.pinned_folders
    assert dock_bar.config.pinned_folders[folder_name] == children


def test_remove_folder_deletes_folder(dock_bar):
    """Test remove_folder removes folder from config."""
    folder_name = "Development"
    dock_bar.config.pinned_folders = {folder_name: ["/app1.desktop"]}
    
    dock_bar.remove_folder(folder_name)
    
    assert folder_name not in dock_bar.config.pinned_folders


def test_add_home_folder(dock_bar):
    """Test add_home_folder adds filesystem path."""
    folder_path = "/home/user/Documents"
    
    dock_bar.add_home_folder(folder_path)
    
    assert folder_path in dock_bar.config.pinned_home_folders


def test_remove_home_folder(dock_bar):
    """Test remove_home_folder removes filesystem path."""
    folder_path = "/home/user/Documents"
    dock_bar.config.pinned_home_folders = [folder_path]
    
    dock_bar.remove_home_folder(folder_path)
    
    assert folder_path not in dock_bar.config.pinned_home_folders


def test_add_app_to_folder(dock_bar):
    """Test add_app_to_folder appends app to folder children."""
    folder_name = "Development"
    dock_bar.config.pinned_folders = {folder_name: ["/app1.desktop"]}
    
    dock_bar.add_app_to_folder(folder_name, "/app2.desktop")
    
    assert "/app2.desktop" in dock_bar.config.pinned_folders[folder_name]


def test_icon_at_returns_none_when_empty(dock_bar):
    """Test _icon_at returns None when no icons present."""
    icon = dock_bar._icon_at(100, 50)
    assert icon is None


def test_reset_scales_sets_all_to_one(dock_bar):
    """Test _reset_scales sets all scales to 1.0."""
    # Add mock icons
    mock_icon1 = Mock()
    mock_icon2 = Mock()
    dock_bar.pinned_icons = [mock_icon1, mock_icon2]
    
    dock_bar._reset_scales()
    
    # Check internal scales array
    assert all(s == 1.0 for s in dock_bar._scales)


def test_get_drop_index_empty_bar(dock_bar):
    """Test _get_drop_index on empty bar returns 0."""
    index = dock_bar._get_drop_index(100)
    assert index == 0


def test_ghost_lifecycle(dock_bar):
    """Test ghost drag indicator start/update/stop cycle."""
    from PyQt6.QtGui import QPixmap
    
    pixmap = QPixmap(48, 48)
    
    # Start ghost
    dock_bar._start_ghost(pixmap, 0, "/test/app.desktop")
    assert dock_bar._ghost_index == 0
    assert dock_bar._dragged_desktop_path == "/test/app.desktop"
    assert dock_bar._ghost_pixmap is not None
    
    # Update ghost
    dock_bar._update_ghost(1)
    assert dock_bar._ghost_index == 1
    
    # Stop ghost
    dock_bar._stop_ghost()
    assert dock_bar._ghost_target_slot_width == 0.0
    assert dock_bar._dragged_desktop_path is None


def test_drag_enter_accepts_app_drags(qapp, dock_bar, tmp_path):
    """Test dragEnterEvent accepts application/x-linxdock-reorder drops."""
    desktop_path = tmp_path / "app.desktop"
    desktop_path.write_text("[Desktop Entry]\nType=Application\nName=Test\n")
    
    from PyQt6.QtCore import QByteArray, QMimeData, QPointF
    mime_data = QMimeData()
    # Use the correct MIME type that dragEnterEvent expects
    mime_data.setData("application/x-linxdock-reorder", QByteArray(str(desktop_path).encode()))
    
    event = Mock()
    event.mimeData.return_value = mime_data
    event.source.return_value = None  # External drag
    event.position.return_value = QPointF(100, 50)
    
    with patch.object(dock_bar, '_start_ghost'), \
         patch.object(dock_bar, '_get_drop_index', return_value=0):
        dock_bar.dragEnterEvent(event)
        event.acceptProposedAction.assert_called_once()


def test_position_properties(qapp, mock_parse_desktop):
    """Test is_vertical property for different positions."""
    config_bottom = DockConfig(position="bottom")
    bar_bottom = DockBar(None, config_bottom)
    assert bar_bottom.is_vertical is False
    bar_bottom.deleteLater()
    
    config_top = DockConfig(position="top")
    bar_top = DockBar(None, config_top)
    assert bar_top.is_vertical is False
    bar_top.deleteLater()
    
    config_left = DockConfig(position="left")
    bar_left = DockBar(None, config_left)
    assert bar_left.is_vertical is True
    bar_left.deleteLater()
    
    config_right = DockConfig(position="right")
    bar_right = DockBar(None, config_right)
    assert bar_right.is_vertical is True
    bar_right.deleteLater()


def test_slot_width_calculation(dock_bar):
    """Test _slot_width calculates correct width for icons."""
    mock_icon = Mock()
    mock_icon.app = Mock()
    mock_icon.app.is_folder = False
    
    # Normal icon: returns _base (icon_size)
    width = dock_bar._slot_width(mock_icon)
    expected = dock_bar.config.icon_size
    assert width == expected


def test_slot_width_separator(dock_bar):
    """Test _slot_width calculates correct width for separators."""
    sep = SeparatorIcon()
    
    # Separator: hardcoded to 12
    width = dock_bar._slot_width(sep)
    assert width == 12


def test_base_size_calculation(dock_bar):
    """Test _base returns icon_size."""
    assert dock_bar._base == dock_bar.config.icon_size


def test_pad_calculation(dock_bar):
    """Test _pad returns appearance padding."""
    assert dock_bar._pad == dock_bar.config.appearance.padding


def test_spacing_calculation(dock_bar):
    """Test _spacing returns appearance icon_spacing."""
    assert dock_bar._spacing == dock_bar.config.appearance.icon_spacing
