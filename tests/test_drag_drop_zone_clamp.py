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


def _make_folder_icon_mock() -> Mock:
    """Minimal mock that looks like a FolderIcon (no app_entry)."""
    icon = MagicMock(spec=[])  # no attributes except those we set
    # FolderIcon does NOT have app_entry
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


def _setup_bar_with_icons(bar, app_count: int, folder_count: int = 1):
    """Populate bar.pinned_icons with app_count AppIcon mocks then folder_count FolderIcon mocks."""
    bar.pinned_icons.clear()
    for i in range(app_count):
        bar.pinned_icons.append(_make_app_icon_mock(f"/apps/app{i}.desktop"))
    for _ in range(folder_count):
        bar.pinned_icons.append(_make_folder_icon_mock())
    bar.home_folder_icons.clear()
    bar.running_icons.clear()
    # Scales: one per slot in _icon_slots() — only pinned items (no trash or separators)
    n_slots = len(bar._icon_slots())
    bar._scales = [1.0] * n_slots


def test_clamp_beyond_pinned_zone_returns_last_slot(dock_bar):
    """When cursor is far right (past folders), reorder clamp returns pinned_app_count."""
    _setup_bar_with_icons(dock_bar, app_count=3, folder_count=1)

    pinned_app_count = 3
    # A very large x value that would land in folder or trash territory
    far_right_x = 99999

    idx = dock_bar._get_drop_index(far_right_x, is_reorder=True)

    assert (
        idx == pinned_app_count
    ), f"Expected index clamped to {pinned_app_count}, got {idx}"


def test_no_clamp_when_not_reorder(dock_bar):
    """Without is_reorder, far-right x still returns pinned_app_count (unchanged logic)."""
    _setup_bar_with_icons(dock_bar, app_count=3, folder_count=1)

    pinned_app_count = 3
    far_right_x = 99999

    # Without is_reorder flag, behavior is identical because the loop exhausts
    # pinned_icons counting only app_entry items.
    idx = dock_bar._get_drop_index(far_right_x, is_reorder=False)

    # The else branch sets idx = pinned_app_count, so both should be equal here.
    assert idx == pinned_app_count


def test_clamp_does_not_affect_valid_positions(dock_bar):
    """Indices inside the Pinned_Zone are unchanged by clamping."""
    _setup_bar_with_icons(dock_bar, app_count=4, folder_count=0)

    # x=0 should map to index 0 (before first icon)
    idx_start = dock_bar._get_drop_index(0, is_reorder=True)
    assert idx_start == 0


def test_clamp_with_zero_pinned_apps(dock_bar):
    """With no pinned apps, clamped index is always 0."""
    _setup_bar_with_icons(dock_bar, app_count=0, folder_count=1)

    idx = dock_bar._get_drop_index(99999, is_reorder=True)
    assert idx == 0


def test_clamp_single_pinned_app(dock_bar):
    """With one pinned app and cursor far right, index is clamped to 1."""
    _setup_bar_with_icons(dock_bar, app_count=1, folder_count=2)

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

    _setup_bar_with_icons(dock_bar, app_count=2, folder_count=0)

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

    _setup_bar_with_icons(dock_bar, app_count=2, folder_count=0)

    trash = MagicMock()
    trash.drag_hover = False
    dock_bar.trash_icon = trash

    # _icon_at returns the trash icon itself.
    monkeypatch.setattr(dock_bar, "_icon_at", lambda x, y: trash)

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
    assert ev.isAccepted(), "Event should still be accepted for reorder"

    icon.close()
    icon.deleteLater()
