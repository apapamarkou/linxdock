"""Tests for trash unpin-only, ghost call counts and the folder ghost
(dock-fixes-round-3, task 11.1).
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from unittest.mock import MagicMock, patch

import pytest
from PyQt6.QtCore import QMimeData, QPointF
from PyQt6.QtGui import QDragLeaveEvent, QPixmap
from PyQt6.QtWidgets import QApplication

from linxdock.config import AppearanceConfig, DockConfig
from linxdock.dock_bar_drag_drop import DropTarget

REORDER = "application/x-linxdock-reorder"
FOLDER = "application/x-linxdock-folder"
APPS = ["/apps/a.desktop", "/apps/b.desktop", "/apps/c.desktop"]


class FakeEvent:
    def __init__(self, mime, x=10, y=10):
        self._mime = mime
        self._pos = QPointF(x, y)
        self.accepted = None

    def mimeData(self):
        return self._mime

    def position(self):
        return self._pos

    def acceptProposedAction(self):
        self.accepted = True

    def accept(self):
        self.accepted = True

    def ignore(self):
        self.accepted = False


def _mime(fmt, payload):
    m = QMimeData()
    m.setData(fmt, payload.encode("utf-8"))
    return m


@pytest.fixture
def dock_bar():
    app = QApplication.instance() or QApplication([])
    cfg = DockConfig(
        position="bottom",
        icon_size=48,
        zoom_enabled=False,
        appearance=AppearanceConfig(padding=8, icon_spacing=6),
        pinned_apps=list(APPS),
    )
    with patch("linxdock.dock_bar.parse_desktop_file", return_value=None):
        from linxdock.dock_bar import DockBar

        bar = DockBar(None, cfg)
    yield bar
    bar.close()
    app.processEvents()


def _mock_ghost(bar):
    bar._start_ghost = MagicMock()
    bar._update_ghost = MagicMock()
    bar._stop_ghost = MagicMock()


# ------------------------------------------------------------------ #
#  Trash: unpin only the dragged app (Req 1.1-1.4)
# ------------------------------------------------------------------ #


def _over_trash(bar):
    bar.trash_icon = MagicMock()
    bar.trash_icon.drag_hover = False
    bar._icon_at = MagicMock(return_value=bar.trash_icon)
    from PyQt6.QtCore import QRect

    bar._stable_trash_rect = MagicMock(return_value=QRect(-100, -100, 300, 300))
    bar._persist = MagicMock()
    bar._rebuild = MagicMock()


def test_drag_over_trash_without_release_keeps_pinned_apps(dock_bar):
    _over_trash(dock_bar)
    dock_bar._start_ghost = MagicMock()
    ev = FakeEvent(_mime(REORDER, APPS[1]))
    dock_bar.dragEnterEvent(ev)
    dock_bar.dragMoveEvent(FakeEvent(_mime(REORDER, APPS[1])))
    assert dock_bar.config.pinned_apps == APPS


def test_classify_reorder_over_trash_is_trash(dock_bar):
    _over_trash(dock_bar)
    assert dock_bar.classify_drop(5, 5, "reorder") == DropTarget("trash")


def test_trash_drop_unpins_only_dragged_app_and_clears_state(dock_bar):
    _over_trash(dock_bar)
    dock_bar._active_reorder_path = APPS[1]
    dock_bar._drag_left_dock_path = APPS[1]
    dock_bar.unpin_app = MagicMock(wraps=dock_bar.unpin_app)
    dock_bar.reorder_pinned_app = MagicMock()
    ev = FakeEvent(_mime(REORDER, APPS[1]))
    dock_bar.dropEvent(ev)
    dock_bar.unpin_app.assert_called_once_with(APPS[1])
    dock_bar.reorder_pinned_app.assert_not_called()
    assert dock_bar.config.pinned_apps == [APPS[0], APPS[2]]
    assert dock_bar._drag_left_dock_path is None
    assert dock_bar._active_reorder_path is None
    assert ev.accepted is True


def test_trash_drop_after_leave_does_not_double_unpin(dock_bar):
    _over_trash(dock_bar)
    dock_bar._active_reorder_path = APPS[0]
    dock_bar._stop_ghost = MagicMock()
    dock_bar.dragLeaveEvent(QDragLeaveEvent())
    assert dock_bar._drag_left_dock_path == APPS[0]
    dock_bar.dropEvent(FakeEvent(_mime(REORDER, APPS[0])))
    assert dock_bar._drag_left_dock_path is None
    assert dock_bar.config.pinned_apps == [APPS[1], APPS[2]]


# ------------------------------------------------------------------ #
#  Ghost call counts over invalid areas (Req 3.1, 3.2, 3.3, 3.5)
# ------------------------------------------------------------------ #


def _move(bar, target):
    bar.classify_drop = MagicMock(return_value=target)
    ev = FakeEvent(_mime(REORDER, APPS[0]))
    bar.dragMoveEvent(ev)
    return ev


def test_valid_to_invalid_stops_ghost_once_and_ignores(dock_bar):
    _mock_ghost(dock_bar)
    dock_bar._drag_ghost_pixmap = QPixmap(8, 8)
    _move(dock_bar, DropTarget("pinned", 1))
    assert dock_bar._start_ghost.call_count == 1
    ev = _move(dock_bar, DropTarget("none"))
    assert dock_bar._stop_ghost.call_count == 1
    assert ev.accepted is False


def test_staying_invalid_does_no_ghost_work(dock_bar):
    _mock_ghost(dock_bar)
    dock_bar._drag_ghost_pixmap = QPixmap(8, 8)
    _move(dock_bar, DropTarget("pinned", 1))
    _move(dock_bar, DropTarget("none"))
    stops = dock_bar._stop_ghost.call_count
    for _ in range(5):
        ev = _move(dock_bar, DropTarget("none"))
        assert ev.accepted is False
    assert dock_bar._stop_ghost.call_count == stops
    assert dock_bar._start_ghost.call_count == 1
    dock_bar._update_ghost.assert_not_called()


def test_invalid_to_valid_reopens_ghost_at_target_index(dock_bar):
    _mock_ghost(dock_bar)
    dock_bar._drag_ghost_pixmap = QPixmap(8, 8)
    _move(dock_bar, DropTarget("pinned", 0))
    _move(dock_bar, DropTarget("none"))
    ev = _move(dock_bar, DropTarget("pinned", 2))
    assert dock_bar._start_ghost.call_count == 2
    assert dock_bar._start_ghost.call_args.args[1] == 2
    assert ev.accepted is True


def test_valid_index_change_slides_ghost_and_same_index_is_noop(dock_bar):
    _mock_ghost(dock_bar)
    dock_bar._drag_ghost_pixmap = QPixmap(8, 8)
    _move(dock_bar, DropTarget("pinned", 0))
    _move(dock_bar, DropTarget("pinned", 1))
    _move(dock_bar, DropTarget("pinned", 1))
    dock_bar._update_ghost.assert_called_once_with(1)
    dock_bar._stop_ghost.assert_not_called()


def test_classify_folder_drag_outside_zone_is_none(dock_bar):
    dock_bar._get_folder_drop_index = MagicMock(return_value=-1)
    assert dock_bar.classify_drop(0, 0, "folder", "home:/x") == DropTarget("none")


# ------------------------------------------------------------------ #
#  Folder ghost (Req 4.1, 4.2, 4.4)
# ------------------------------------------------------------------ #


def test_folder_drag_enter_starts_ghost_with_home_path(dock_bar):
    dock_bar._get_folder_drop_index = MagicMock(return_value=1)
    pm = QPixmap(8, 8)
    dock_bar._folder_pixmap_for_payload = MagicMock(return_value=pm)
    dock_bar._start_ghost = MagicMock()
    ev = FakeEvent(_mime(FOLDER, "home:/data/docs"))
    dock_bar.dragEnterEvent(ev)
    dock_bar._start_ghost.assert_called_once_with(pm, 1, "home:/data/docs")
    assert dock_bar.insertion_index == 1
    assert ev.accepted is True


def test_folder_ghost_collapses_dragged_slot(dock_bar):
    dock_bar._get_folder_drop_index = MagicMock(return_value=0)
    dock_bar._folder_pixmap_for_payload = MagicMock(return_value=QPixmap(8, 8))
    dock_bar.dragEnterEvent(FakeEvent(_mime(FOLDER, "home:/data/docs")))
    assert dock_bar._dragged_desktop_path == "home:/data/docs"
    assert dock_bar._ghost_index == 0


def test_folder_drop_reorders_to_ghost_index(dock_bar):
    dock_bar.reorder_home_folder = MagicMock()
    dock_bar.insertion_index = 2
    dock_bar._stop_ghost = MagicMock()
    dock_bar.dropEvent(FakeEvent(_mime(FOLDER, "home:/data/docs")))
    dock_bar.reorder_home_folder.assert_called_once_with("/data/docs", 2)


def test_folder_drop_outside_zone_does_not_reorder(dock_bar):
    dock_bar.reorder_home_folder = MagicMock()
    dock_bar.insertion_index = -1
    dock_bar._stop_ghost = MagicMock()
    dock_bar.dropEvent(FakeEvent(_mime(FOLDER, "home:/data/docs")))
    dock_bar.reorder_home_folder.assert_not_called()
