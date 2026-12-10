"""pytest-qt tests for bounce and zoom preservation during app launch.

Validates:
    Requirement 2.1 – DockBar keeps Zoom_State unchanged while bounce runs.
    Requirement 2.2 – Bounce continues after a window first appears; it only
                      stops when the natural animation finishes (window ready).
    Requirement 2.3 – DockBar keeps Zoom_State unchanged when window appears.
    Requirement 2.4 – Layout size change triggers _refresh_zoom(), not
                      _reset_scales(), so zoom is recomputed from cursor.
"""

from unittest.mock import patch

import pytest
from PyQt6.QtCore import QSequentialAnimationGroup
from PyQt6.QtWidgets import QApplication

from linxdock.app_icon import AppIcon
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
        bounce_on_launch=True,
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


def _make_pinned_icon(bar, desktop_path: str, is_running: bool = False) -> AppIcon:
    """Return a real AppIcon parented to *bar*."""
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
# Requirement 2.1 – zoom unchanged while bounce runs
# ---------------------------------------------------------------------------


def test_zoom_unchanged_while_bounce_runs(qapp, dock_bar):
    """Req 2.1: Zoom_State must remain unchanged while the bounce animation runs.

    After a launch click the user may still be hovering; _refresh_zoom() must
    preserve the current non-trivial scales rather than snapping to 1.0.
    """
    icon = _make_pinned_icon(dock_bar, "/test/app.desktop", is_running=False)
    dock_bar.pinned_icons = [icon]
    dock_bar._reset_scales()

    # Simulate the cursor hovering: set a non-trivial zoom scale.
    dock_bar._last_cursor_x = 300
    dock_bar._scales = [1.4]
    dock_bar._target_scales = [1.4]

    # Start the bounce (simulating a click-to-launch).
    icon.start_bounce()
    assert icon.bounce_animation is not None
    assert icon.bounce_animation.state() == QSequentialAnimationGroup.State.Running

    # Now the app appears in the running map (window first appears).
    # This calls _refresh_zoom() – zoom must NOT snap to 1.0.
    with patch.object(dock_bar, "_place_hit_widgets"):
        dock_bar.update_running_apps({"/test/app.desktop": [(1, "TestApp")]})

    # Zoom was preserved (not reset to 1.0) while bounce was active.
    assert dock_bar._scales != [
        1.0
    ], "Zoom was reset to 1.0 while bounce animation was running (Req 2.1)"


# ---------------------------------------------------------------------------
# Requirement 2.2 – bounce continues after window first appears
# ---------------------------------------------------------------------------


def test_bounce_continues_after_window_appears(qapp, dock_bar):
    """Req 2.2: When the window first appears, the bounce must keep running.

    update_running_apps() must not call stop_bounce() on a bouncing icon.
    """
    icon = _make_pinned_icon(dock_bar, "/test/app.desktop", is_running=False)
    dock_bar.pinned_icons = [icon]
    dock_bar._reset_scales()

    # Launch: start bounce.
    icon.start_bounce()
    assert icon.bounce_animation.state() == QSequentialAnimationGroup.State.Running

    # Window appears.
    with patch.object(dock_bar, "_place_hit_widgets"):
        dock_bar.update_running_apps({"/test/app.desktop": [(1, "TestApp")]})

    # Bounce must still be running — stop_bounce() must not have been called.
    assert (
        icon.bounce_animation is not None
    ), "bounce_animation was set to None (Req 2.2) — stop_bounce() was called"
    assert (
        icon.bounce_animation.state() == QSequentialAnimationGroup.State.Running
    ), "Bounce was stopped when window first appeared (Req 2.2)"


def test_stop_bounce_not_called_on_window_appearance(qapp, dock_bar):
    """Req 2.2: update_running_apps must never call stop_bounce() on a bouncing icon."""
    icon = _make_pinned_icon(dock_bar, "/test/app.desktop", is_running=False)
    dock_bar.pinned_icons = [icon]
    dock_bar._reset_scales()

    icon.start_bounce()

    with (
        patch.object(icon, "stop_bounce") as stop_spy,
        patch.object(dock_bar, "_place_hit_widgets"),
    ):
        dock_bar.update_running_apps({"/test/app.desktop": [(1, "TestApp")]})

    stop_spy.assert_not_called(), "stop_bounce() was called when window appeared (Req 2.2)"


def test_start_bounce_not_called_again_while_bouncing(qapp, dock_bar):
    """Req 2.2: A second update_running_apps for the same running app must not
    restart the bounce animation.
    """
    icon = _make_pinned_icon(dock_bar, "/test/app.desktop", is_running=False)
    dock_bar.pinned_icons = [icon]
    dock_bar._reset_scales()
    dock_bar._suppress_bounce = False

    # First update: app becomes running and starts bouncing.
    with patch.object(dock_bar, "_place_hit_widgets"):
        dock_bar.update_running_apps({"/test/app.desktop": [(1, "TestApp")]})

    # Second update: window gets more info (e.g. title changes) — still running.
    with (
        patch.object(icon, "start_bounce") as start_spy,
        patch.object(dock_bar, "_place_hit_widgets"),
    ):
        dock_bar.update_running_apps(
            {"/test/app.desktop": [(1, "TestApp"), (2, "Doc")]}
        )

    start_spy.assert_not_called(), (
        "start_bounce() was called again on a second running-apps update (Req 2.2)"
    )


# ---------------------------------------------------------------------------
# Requirement 2.3 – zoom unchanged when window appears
# ---------------------------------------------------------------------------


def test_zoom_unchanged_when_window_appears(qapp, dock_bar):
    """Req 2.3: DockBar must keep Zoom_State unchanged when the window appears."""
    icon = _make_pinned_icon(dock_bar, "/test/app.desktop", is_running=False)
    dock_bar.pinned_icons = [icon]
    dock_bar._reset_scales()

    # Set a non-trivial zoom scale (user is hovering).
    dock_bar._last_cursor_x = 400
    dock_bar._scales = [1.3]
    dock_bar._target_scales = [1.3]

    # Window appears.
    with patch.object(dock_bar, "_place_hit_widgets"):
        dock_bar.update_running_apps({"/test/app.desktop": [(1, "TestApp")]})

    # Zoom must not have snapped to 1.0.
    assert dock_bar._scales != [
        1.0
    ], "Zoom was reset to 1.0 when the launch window appeared (Req 2.3)"


def test_refresh_zoom_called_not_reset_scales_on_window_appear(qapp, dock_bar):
    """Req 2.3: update_running_apps calls _refresh_zoom(), never _reset_scales()."""
    icon = _make_pinned_icon(dock_bar, "/test/app.desktop", is_running=False)
    dock_bar.pinned_icons = [icon]
    dock_bar._reset_scales()

    with (
        patch.object(
            dock_bar, "_refresh_zoom", wraps=dock_bar._refresh_zoom
        ) as refresh_spy,
        patch.object(dock_bar, "_reset_scales") as reset_spy,
        patch.object(dock_bar, "_place_hit_widgets"),
    ):
        dock_bar.update_running_apps({"/test/app.desktop": [(1, "TestApp")]})

    refresh_spy.assert_called_once()
    reset_spy.assert_not_called(), "_reset_scales() was called on window appearance (Req 2.3)"


# ---------------------------------------------------------------------------
# Requirement 2.4 – layout size change uses _refresh_zoom(), not _reset_scales()
# ---------------------------------------------------------------------------


def test_new_running_icon_added_uses_refresh_zoom_not_reset(qapp, dock_bar):
    """Req 2.4: When a new running icon is added (layout grows), _refresh_zoom()
    is called and _reset_scales() is NOT.
    """
    icon = _make_pinned_icon(dock_bar, "/pinned/app.desktop", is_running=True)
    dock_bar.pinned_icons = [icon]
    dock_bar._reset_scales()

    # Provide an existing cursor position so zoom is active.
    dock_bar._last_cursor_x = 350
    dock_bar._scales = [1.3]
    dock_bar._target_scales = [1.3]

    with (
        patch("linxdock.dock_bar_state.parse_desktop_file") as mock_parse,
        patch.object(
            dock_bar, "_refresh_zoom", wraps=dock_bar._refresh_zoom
        ) as refresh_spy,
        patch.object(dock_bar, "_reset_scales") as reset_spy,
        patch.object(dock_bar, "_place_hit_widgets"),
    ):
        # Return None so no new AppIcon is created (simpler), but the slot
        # count changes are what _refresh_zoom() handles.
        mock_parse.return_value = None
        dock_bar.update_running_apps(
            {
                "/pinned/app.desktop": [(1, "PinnedApp")],
                "/unpinned/other.desktop": [(2, "OtherApp")],
            }
        )

    refresh_spy.assert_called_once()
    reset_spy.assert_not_called(), "_reset_scales() was called on layout grow (Req 2.4)"


def test_refresh_zoom_extends_scales_on_layout_grow(qapp, dock_bar):
    """Req 2.4: _refresh_zoom() extends _scales when the slot count grows,
    rather than wiping the existing values.
    """
    icon = _make_pinned_icon(dock_bar, "/test/app.desktop")
    dock_bar.pinned_icons = [icon]
    dock_bar._reset_scales()

    # Set a non-default scale to detect overwrite.
    dock_bar._scales = [1.3]
    dock_bar._target_scales = [1.3]
    dock_bar._last_cursor_x = None  # no cursor → fall-back to 1.0 targets

    extra_icon = _make_pinned_icon(dock_bar, "/test/other.desktop")

    def two_slots():
        return [icon, extra_icon]

    with (
        patch.object(dock_bar, "_icon_slots", side_effect=two_slots),
        patch.object(dock_bar, "_set_target_scales") as mock_set,
    ):
        dock_bar._refresh_zoom()

    # _scales must have been extended, not wiped.
    assert (
        dock_bar._scales[0] == 1.3
    ), "Existing scale was overwritten during layout grow (Req 2.4)"
    # Target scales must reflect the new length.
    args = mock_set.call_args[0][0]
    assert len(args) == 2, "Target scales length must match new slot count (Req 2.4)"


def test_zoom_scales_not_reset_when_layout_grows_during_bounce(qapp, dock_bar):
    """Req 2.4: When a new running icon appears (layout grows) while a pinned
    icon is bouncing, the existing zoom scales are preserved.
    """
    icon = _make_pinned_icon(dock_bar, "/test/app.desktop", is_running=False)
    dock_bar.pinned_icons = [icon]
    dock_bar._reset_scales()

    dock_bar._last_cursor_x = 300
    dock_bar._scales = [1.4]
    dock_bar._target_scales = [1.4]

    # Bounce starts (simulated launch).
    icon.start_bounce()
    assert icon.bounce_animation.state() == QSequentialAnimationGroup.State.Running

    # A new *unpinned* running app appears simultaneously, growing the layout.
    with (
        patch("linxdock.dock_bar_state.parse_desktop_file") as mock_parse,
        patch.object(dock_bar, "_place_hit_widgets"),
    ):
        mock_parse.return_value = None
        dock_bar.update_running_apps(
            {
                "/test/app.desktop": [(1, "TestApp")],
                "/other/app.desktop": [(2, "OtherApp")],
            }
        )

    # First scale must NOT have been reset to 1.0.
    assert (
        dock_bar._scales[0] != 1.0
    ), "Scale for bouncing icon was reset to 1.0 during layout grow (Req 2.4)"

    # Bounce is still running.
    assert icon.bounce_animation is not None
    assert icon.bounce_animation.state() == QSequentialAnimationGroup.State.Running
