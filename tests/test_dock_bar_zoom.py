"""pytest-qt tests for zoom preservation on running-app layout changes.

Validates:
    Requirement 1.1 – DockBar keeps Zoom_State unchanged when a running app's
                      window appears.
    Requirement 1.2 – Running-apps snapshot update recomputes icon layout
                      without resetting Zoom_State.
"""

from unittest.mock import patch

import pytest
from PyQt6.QtWidgets import QApplication

from linxdock.config import AppearanceConfig, DockConfig
from linxdock.desktop_entry import AppEntry
from linxdock.dock_bar import DockBar
from tests.conftest import destroy_widget

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


@pytest.fixture
def config():
    return DockConfig(
        position="bottom",
        icon_size=48,
        zoom_enabled=True,
        zoom_factor=1.5,
        zoom_range=3,
        appearance=AppearanceConfig(padding=8, icon_spacing=6),
        pinned_apps=[],
    )


@pytest.fixture
def mock_parse_desktop():
    with patch("linxdock.dock_bar.parse_desktop_file") as mock:
        mock.return_value = None
        yield mock


@pytest.fixture
def dock_bar(qapp, config, mock_parse_desktop):
    bar = DockBar(None, config)
    yield bar
    destroy_widget(bar)


def _make_app_icon(bar, desktop_path: str, is_running: bool = False):
    """Create a real AppIcon parented to *bar* for a fake desktop file."""
    from linxdock.app_icon import AppIcon

    entry = AppEntry(
        desktop_path=desktop_path,
        name="TestApp",
        icon_name="application-x-executable",
        icon_path=None,
        exec_cmd="/usr/bin/testapp",
        is_pinned=True,
        is_running=is_running,
    )
    icon = AppIcon(entry, bar.config)
    icon.setParent(bar)
    icon.hide()
    return icon


# ---------------------------------------------------------------------------
# Requirement 1.1 – zoom preserved when running-app window appears
# ---------------------------------------------------------------------------


def test_zoom_not_reset_when_running_app_window_appears(qapp, dock_bar):
    """Req 1.1: Zoom_State must remain unchanged when a window appears for a
    running app (i.e. update_running_apps is called while zoom is active).
    """
    # Set up one pinned icon for a "running" app.
    icon = _make_app_icon(dock_bar, "/test/app.desktop", is_running=True)
    dock_bar.pinned_icons = [icon]
    dock_bar._reset_scales()

    # Simulate user hovering over the icon: store a cursor position and set
    # a non-trivial zoom scale so we can detect if it's wiped.
    dock_bar._last_cursor_x = 300
    dock_bar._scales = [1.3]
    dock_bar._target_scales = [1.3]

    # Simulate the window appearing: the task manager fires update_running_apps.
    running_apps = {"/test/app.desktop": [(42, "TestApp — Document")]}
    with patch.object(dock_bar, "_place_hit_widgets"):
        dock_bar.update_running_apps(running_apps)

    # Zoom must NOT have been reset to 1.0.
    # _refresh_zoom recomputes from _last_cursor_x; without a real screen the
    # _apply_zoom call will fall through (no geometry), but _scales must not
    # have been blindly zeroed.  We assert the scales array is still length ≥ 1
    # and was not silently reset to all-1.0 by the old _reset_scales() path.
    assert dock_bar._scales != [
        1.0
    ], "update_running_apps reset zoom to 1.0 (old _reset_scales() bug)"


# ---------------------------------------------------------------------------
# Requirement 1.2 – layout recomputes from cursor, not reset
# ---------------------------------------------------------------------------


def test_zoom_recomputed_from_cursor_on_running_update(qapp, dock_bar):
    """Req 1.2: When running-apps snapshot updates, _refresh_zoom() is called
    (not _reset_scales()), and it uses the stored cursor x.
    """
    icon = _make_app_icon(dock_bar, "/test/app.desktop", is_running=False)
    dock_bar.pinned_icons = [icon]
    dock_bar._reset_scales()

    # Give the bar a known cursor position.
    dock_bar._last_cursor_x = 500

    with (
        patch.object(dock_bar, "_refresh_zoom", wraps=dock_bar._refresh_zoom) as spy,
        patch.object(dock_bar, "_reset_scales") as reset_spy,
        patch.object(dock_bar, "_place_hit_widgets"),
    ):
        dock_bar.update_running_apps({"/test/app.desktop": [(1, "TestApp")]})

    # _refresh_zoom must have been called.
    spy.assert_called_once()
    # _reset_scales must NOT have been called by the running-state path.
    reset_spy.assert_not_called()


def test_refresh_zoom_resets_to_one_when_no_cursor(qapp, dock_bar):
    """When no cursor is stored (dock started, mouse never entered), _refresh_zoom
    falls back to target scales of 1.0 — identical to _reset_scales behaviour.
    """
    icon = _make_app_icon(dock_bar, "/test/app.desktop")
    dock_bar.pinned_icons = [icon]
    dock_bar._reset_scales()

    # Ensure no cursor is stored.
    dock_bar._last_cursor_x = None
    dock_bar._scales = [1.4]
    dock_bar._target_scales = [1.4]

    with patch.object(dock_bar, "_place_hit_widgets"):
        dock_bar._refresh_zoom()

    assert dock_bar._target_scales == [
        1.0
    ], "_refresh_zoom with no cursor should target 1.0"


def test_refresh_zoom_adjusts_scales_length_on_icon_add(qapp, dock_bar):
    """Req 1.2: When a new unpinned running icon is added (layout grows), the
    _scales list must be extended rather than cleared.
    """
    icon = _make_app_icon(dock_bar, "/test/app.desktop")
    dock_bar.pinned_icons = [icon]
    dock_bar._reset_scales()

    # Set a non-default scale to detect overwrite.
    dock_bar._scales = [1.3]
    dock_bar._target_scales = [1.3]
    dock_bar._last_cursor_x = None  # no cursor → fall-back to 1.0 targets

    # Simulate a new unpinned running icon arriving by patching _icon_slots
    # to return two items (the original + a new one).
    extra_icon = _make_app_icon(dock_bar, "/test/other.desktop")

    def two_slots():
        return [icon, extra_icon]

    with patch.object(dock_bar, "_icon_slots", side_effect=two_slots):
        with patch.object(dock_bar, "_set_target_scales") as mock_set:
            dock_bar._refresh_zoom()
            # Must have been called with two entries (one per slot).
            args = mock_set.call_args[0][0]
            assert len(args) == 2, "Target scales length must match new slot count"
