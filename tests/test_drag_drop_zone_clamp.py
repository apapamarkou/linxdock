"""Tests for pinned-app drop slot clamping to the Pinned_Zone (Req 3.1, 3.2, 3.4).

Verifies that _get_drop_index with is_reorder=True never returns an index
beyond the last pinned app slot, even when the cursor is over the folder or
trash section of the dock.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from unittest.mock import MagicMock, Mock, patch

import pytest
from PyQt6.QtWidgets import QApplication

from linxdock.config import AppearanceConfig, DockConfig

# ------------------------------------------------------------------ #
#  Helpers
# ------------------------------------------------------------------ #


def _make_app_icon_mock(desktop_path: str) -> Mock:
    """Minimal mock that looks like a pinned AppIcon."""
    icon = MagicMock()
    icon.app_entry = MagicMock()
    icon.app_entry.desktop_path = desktop_path
    return icon


# ------------------------------------------------------------------ #
#  Fixtures
# ------------------------------------------------------------------ #


@pytest.fixture
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


@pytest.fixture
def config():
    return DockConfig(
        position="bottom",
        icon_size=48,
        zoom_enabled=False,
        appearance=AppearanceConfig(padding=8, icon_spacing=6),
        pinned_apps=[],
    )


@pytest.fixture
def dock_bar(qapp, config):
    with patch("linxdock.dock_bar.parse_desktop_file", return_value=None):
        from linxdock.dock_bar import DockBar

        bar = DockBar(None, config)
    yield bar
    bar.close()
    qapp.processEvents()


# ------------------------------------------------------------------ #
#  _get_drop_index clamping tests
# ------------------------------------------------------------------ #


def _setup_bar_with_icons(bar, app_count: int):
    """Populate bar.pinned_icons with app_count AppIcon mocks."""
    bar.pinned_icons.clear()
    for i in range(app_count):
        bar.pinned_icons.append(_make_app_icon_mock(f"/apps/app{i}.desktop"))
    bar.home_folder_icons.clear()
    bar.running_icons.clear()
    # Scales: one per slot in _icon_slots() — only pinned items (no trash or separators)
    n_slots = len(bar._icon_slots())
    bar._scales = [1.0] * n_slots


def test_clamp_beyond_pinned_zone_returns_last_slot(dock_bar):
    """When cursor is far right, reorder clamp returns pinned_app_count."""
    _setup_bar_with_icons(dock_bar, app_count=3)

    pinned_app_count = 3
    # A very large x value that would land beyond all icons
    far_right_x = 99999

    idx = dock_bar._get_drop_index(far_right_x, is_reorder=True)

    assert (
        idx == pinned_app_count
    ), f"Expected index clamped to {pinned_app_count}, got {idx}"


def test_no_clamp_when_not_reorder(dock_bar):
    """Without is_reorder, far-right x still returns pinned_app_count (unchanged logic)."""
    _setup_bar_with_icons(dock_bar, app_count=3)

    pinned_app_count = 3
    far_right_x = 99999

    # Without is_reorder flag, behavior is identical because the loop exhausts
    # pinned_icons counting only app_entry items.
    idx = dock_bar._get_drop_index(far_right_x, is_reorder=False)

    # The else branch sets idx = pinned_app_count, so both should be equal here.
    assert idx == pinned_app_count


def test_clamp_does_not_affect_valid_positions(dock_bar):
    """Indices inside the Pinned_Zone are unchanged by clamping."""
    _setup_bar_with_icons(dock_bar, app_count=4)

    # x=0 should map to index 0 (before first icon)
    idx_start = dock_bar._get_drop_index(0, is_reorder=True)
    assert idx_start == 0


def test_clamp_with_zero_pinned_apps(dock_bar):
    """With no pinned apps, clamped index is always 0."""
    _setup_bar_with_icons(dock_bar, app_count=0)

    idx = dock_bar._get_drop_index(99999, is_reorder=True)
    assert idx == 0


def test_clamp_single_pinned_app(dock_bar):
    """With one pinned app and cursor far right, index is clamped to 1."""
    _setup_bar_with_icons(dock_bar, app_count=1)

    idx = dock_bar._get_drop_index(99999, is_reorder=True)
    assert idx == 1


# ------------------------------------------------------------------ #
#  Trash-delete visual state (Req 3.3)
# ------------------------------------------------------------------ #


def _make_reorder_mime():
    """QMimeData carrying a reorder payload."""
    from PyQt6.QtCore import QByteArray, QMimeData

    mime = QMimeData()
    mime.setData(
        "application/x-linxdock-reorder",
        QByteArray("/apps/app0.desktop".encode("utf-8")),
    )
    return mime


def _make_drag_move_event(x: int, y: int, mime):
    """Minimal DragMove event at (x, y) carrying mime."""
    from PyQt6.QtCore import QEvent, QPoint, Qt
    from PyQt6.QtGui import QDragMoveEvent

    ev = QDragMoveEvent(
        QPoint(x, y),
        Qt.DropAction.MoveAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        QEvent.Type.DragMove,
    )
    ev._mime_ref = mime  # prevent GC
    return ev


def test_trash_hover_not_set_when_cursor_outside_trash(dock_bar, monkeypatch):
    """Req 3.3: trash-delete visual state stays False when cursor is NOT over TrashIcon."""
    from unittest.mock import MagicMock

    _setup_bar_with_icons(dock_bar, app_count=2)

    # Create a mock TrashIcon that is NOT the icon at the cursor position.
    trash = MagicMock()
    trash.drag_hover = False
    dock_bar.trash_icon = trash

    # _icon_at returns something other than trash_icon (cursor is over an app icon).
    other_icon = MagicMock()
    monkeypatch.setattr(dock_bar, "_icon_at", lambda x, y: other_icon)

    mime = _make_reorder_mime()
    # Simulate a mid-dock position
    dock_bar.insertion_index = 0
    ev = _make_drag_move_event(50, 24, mime)
    dock_bar.dragMoveEvent(ev)

    assert (
        trash.drag_hover is False
    ), "Trash hover should stay False when cursor is not over TrashIcon during reorder"


def test_trash_hover_set_when_cursor_over_trash(dock_bar, monkeypatch):
    """Req 3.3: trash-delete visual state is True when cursor IS over TrashIcon."""
    from unittest.mock import MagicMock

    _setup_bar_with_icons(dock_bar, app_count=2)

    trash = MagicMock()
    trash.drag_hover = False
    dock_bar.trash_icon = trash

    # _icon_at returns the trash icon itself.
    monkeypatch.setattr(dock_bar, "_icon_at", lambda x, y: trash)
    from PyQt6.QtCore import QRect

    monkeypatch.setattr(
        dock_bar, "_stable_trash_rect", lambda: QRect(352, -24, 96, 96)
    )

    mime = _make_reorder_mime()
    dock_bar.insertion_index = 0
    ev = _make_drag_move_event(400, 24, mime)
    dock_bar.dragMoveEvent(ev)

    assert (
        trash.drag_hover is True
    ), "Trash hover should be True when cursor is over TrashIcon during reorder"


def test_trash_icon_drag_enter_no_hover_for_reorder(qapp):
    """Req 3.3: TrashIcon.dragEnterEvent does NOT set drag_hover for reorder mime."""
    from unittest.mock import patch

    from PyQt6.QtCore import QByteArray, QMimeData, QPoint, Qt
    from PyQt6.QtGui import QDragEnterEvent

    from linxdock.config import DockConfig
    from linxdock.trash_icon import TrashIcon

    with patch("linxdock.trash_icon.TrashScannerThread") as FakeThread:
        fake = MagicMock()
        fake.isRunning.return_value = False
        FakeThread.return_value = fake

        with patch("linxdock.trash_icon.Path.home", return_value=MagicMock()):
            icon = TrashIcon(DockConfig(icon_size=48))

    mime = QMimeData()
    mime.setData(
        "application/x-linxdock-reorder",
        QByteArray(b"/apps/app.desktop"),
    )
    ev = QDragEnterEvent(
        QPoint(5, 5),
        Qt.DropAction.MoveAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    ev._mime_ref = mime

    icon.dragEnterEvent(ev)

    assert (
        icon.drag_hover is False
    ), "TrashIcon must NOT set drag_hover for reorder drags (DockBar manages it)"
    assert not ev.isAccepted(), "Reorder drags are handled by DockBar, not TrashIcon"

    icon.close()
    icon.deleteLater()


def test_invalid_area_closes_ghost_once_and_ignores(dock_bar, monkeypatch):
    """Req 3.2-3.5: ghost closes once on entering invalid area; event ignored."""
    from unittest.mock import MagicMock

    from linxdock.dock_bar_drag_drop import DropTarget

    _setup_bar_with_icons(dock_bar, app_count=2)
    dock_bar.trash_icon = None
    stop = MagicMock(side_effect=dock_bar._stop_ghost)
    monkeypatch.setattr(dock_bar, "_stop_ghost", stop)
    start = MagicMock()
    update = MagicMock()
    monkeypatch.setattr(dock_bar, "_start_ghost", start)
    monkeypatch.setattr(dock_bar, "_update_ghost", update)
    dock_bar._last_target = DropTarget("pinned", 0)
    dock_bar._drag_ghost_pixmap = object()
    dock_bar._drag_ghost_path = "/apps/app0.desktop"
    monkeypatch.setattr(
        dock_bar, "classify_drop", lambda x, y, k, p="": DropTarget("none")
    )
    mime = _make_reorder_mime()
    for _ in range(3):
        ev = _make_drag_move_event(5000, 24, mime)
        dock_bar.dragMoveEvent(ev)
        assert not ev.isAccepted()
    assert stop.call_count == 1
    start.assert_not_called()
    update.assert_not_called()

    monkeypatch.setattr(
        dock_bar, "classify_drop", lambda x, y, k, p="": DropTarget("pinned", 1)
    )
    ev = _make_drag_move_event(50, 24, mime)
    dock_bar.dragMoveEvent(ev)
    assert ev.isAccepted()
    start.assert_called_once()
    assert start.call_args.args[1] == 1


# ------------------------------------------------------------------ #
#  Folder drag ghost (Req 4.1-4.5)
# ------------------------------------------------------------------ #


def _folder_mock(path: str):
    from linxdock.folder_icon import HomeDirFolderIcon

    ic = MagicMock(spec=HomeDirFolderIcon)
    ic.folder_path = path
    return ic


def _layout(slots, dragged, ghost_index=0, ghost_w=0.0):
    from linxdock.dock_bar_layout import compute_layout

    return compute_layout(
        slots,
        [1.0] * len(slots),
        48,
        6,
        8,
        ghost_index,
        ghost_w,
        ghost_w,
        -1,
        0.0,
        dragged,
        [],
    )


def test_folder_drag_collapses_dragged_slot_and_places_ghost():
    f = [_folder_mock(f"/h/{n}") for n in "abc"]
    full = _layout(f, None)
    collapsed = _layout(f, "home:/h/b")
    assert collapsed[4] == [0, 2]
    assert collapsed[0] < full[0]
    ghost = _layout(f, "home:/h/b", ghost_index=1, ghost_w=48.0)
    assert ghost[4] == [0, -1, 2]
    assert ghost[2] == 1


def test_folder_drag_ghost_at_end_follows_last_folder():
    f = [_folder_mock(f"/h/{n}") for n in "ab"]
    ghost = _layout(f, "home:/h/a", ghost_index=1, ghost_w=48.0)
    assert ghost[4] == [1, -1]


def test_folder_drag_enter_starts_ghost_with_home_path(dock_bar, monkeypatch):
    start = MagicMock()
    monkeypatch.setattr(dock_bar, "_start_ghost", start)
    monkeypatch.setattr(dock_bar, "_get_folder_drop_index", lambda x, p: 0)
    monkeypatch.setattr(dock_bar, "_folder_pixmap_for_payload", lambda p: object())
    from PyQt6.QtCore import QByteArray, QMimeData

    mime = QMimeData()
    mime.setData("application/x-linxdock-folder", QByteArray(b"home:/h/a"))
    ev = MagicMock()
    ev.mimeData.return_value = mime
    dock_bar.dragEnterEvent(ev)
    assert start.call_args.args[2] == "home:/h/a"


def test_reorder_drop_on_trash_unpins_once_and_clears_flags(dock_bar, monkeypatch):
    """Req 1.2-1.4: DockBar.dropEvent unpins exactly the dragged app."""
    from unittest.mock import MagicMock
    from PyQt6.QtCore import QByteArray, QMimeData, QPointF, Qt
    from PyQt6.QtGui import QDropEvent

    _setup_bar_with_icons(dock_bar, app_count=3)
    dock_bar.trash_icon = MagicMock()
    unpin = MagicMock()
    reorder = MagicMock()
    monkeypatch.setattr(dock_bar, "unpin_app", unpin)
    monkeypatch.setattr(dock_bar, "reorder_pinned_app", reorder)
    monkeypatch.setattr(dock_bar, "_icon_at", lambda x, y=None: dock_bar.trash_icon)
    dock_bar._drag_left_dock_path = "/apps/app1.desktop"
    dock_bar._active_reorder_path = "/apps/app1.desktop"
    mime = QMimeData()
    mime.setData("application/x-linxdock-reorder", QByteArray(b"/apps/app1.desktop"))
    ev = QDropEvent(
        QPointF(5, 5),
        Qt.DropAction.MoveAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    dock_bar.dropEvent(ev)
    unpin.assert_called_once_with("/apps/app1.desktop")
    reorder.assert_not_called()
    assert dock_bar._drag_left_dock_path is None
    assert dock_bar._active_reorder_path is None
