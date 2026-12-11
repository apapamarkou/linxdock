"""Tests for external directory and .desktop drops on the DockBar
(Req 9.1, 9.2, 9.3, 9.5, 10.1, 10.2, 10.3, 10.4, 10.6)."""

import logging
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from unittest.mock import MagicMock, patch

import pytest
from PyQt6.QtCore import QMimeData, QPointF, Qt, QUrl
from PyQt6.QtGui import QDropEvent
from PyQt6.QtWidgets import QApplication

from linxdock.config import AppearanceConfig, DockConfig
from linxdock.dock_bar_drag_drop import DropTarget


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def dock_bar(qapp):
    config = DockConfig(
        position="bottom",
        icon_size=48,
        zoom_enabled=False,
        appearance=AppearanceConfig(padding=8, icon_spacing=6),
        pinned_apps=[],
    )
    with patch("linxdock.dock_bar.parse_desktop_file", return_value=None):
        from linxdock.dock_bar import DockBar

        bar = DockBar(None, config)
    bar._persist = MagicMock()
    bar._rebuild = MagicMock()
    yield bar
    bar.close()
    qapp.processEvents()


def _drop(bar, paths):
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(p)) for p in paths])
    ev = QDropEvent(
        QPointF(5, 5),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    ev._mime_ref = mime
    bar.dropEvent(ev)
    return ev


def _desktop(tmp_path, name="a.desktop"):
    p = tmp_path / name
    p.write_text("[Desktop Entry]\nType=Application\nName=A\nExec=a\n")
    return p


# ---------------------------- directories ---------------------------- #


def test_directory_drop_in_folder_zone_adds_folder_at_index(dock_bar, tmp_path):
    d = tmp_path / "docs"
    d.mkdir()
    dock_bar.add_home_folder = MagicMock()
    dock_bar.classify_drop = MagicMock(return_value=DropTarget("folder", 2))
    ev = _drop(dock_bar, [d])
    dock_bar.add_home_folder.assert_called_once_with(str(d), 2)
    assert ev.isAccepted()


def test_directory_drop_over_folder_icon_not_added(dock_bar, tmp_path):
    d = tmp_path / "docs"
    d.mkdir()
    dock_bar.add_home_folder = MagicMock()
    dock_bar.classify_drop = MagicMock(return_value=DropTarget("folder_icon"))
    child = MagicMock()
    dock_bar.childAt = MagicMock(return_value=child)
    _drop(dock_bar, [d])
    dock_bar.add_home_folder.assert_not_called()
    child.dropEvent.assert_called_once()


def test_duplicate_directory_ignored(dock_bar, tmp_path):
    d = tmp_path / "docs"
    d.mkdir()
    dock_bar.config.pinned_home_folders = [str(d)]
    dock_bar.classify_drop = MagicMock(return_value=DropTarget("folder", 0))
    _drop(dock_bar, [d])
    assert dock_bar.config.pinned_home_folders == [str(d)]
    dock_bar._persist.assert_not_called()


def test_add_home_folder_inserts_at_index_and_ignores_duplicate(dock_bar):
    dock_bar.config.pinned_home_folders = ["/a", "/b"]
    dock_bar.add_home_folder("/c", 1)
    assert dock_bar.config.pinned_home_folders == ["/a", "/c", "/b"]
    dock_bar.add_home_folder("/c", 0)
    assert dock_bar.config.pinned_home_folders == ["/a", "/c", "/b"]
    assert dock_bar._persist.call_count == 1


def test_non_directory_url_not_added_as_folder(dock_bar, tmp_path):
    f = tmp_path / "file.txt"
    f.write_text("x")
    dock_bar.add_home_folder = MagicMock()
    dock_bar.pin_app = MagicMock()
    dock_bar.childAt = MagicMock(return_value=None)
    ev = _drop(dock_bar, [f])
    dock_bar.add_home_folder.assert_not_called()
    dock_bar.pin_app.assert_not_called()
    assert not ev.isAccepted()


# ------------------------------ .desktop ----------------------------- #


def test_desktop_drop_pins_at_index_without_launching(dock_bar, tmp_path):
    p = _desktop(tmp_path)
    dock_bar.pin_app = MagicMock()
    dock_bar.classify_drop = MagicMock(return_value=DropTarget("pinned", 1))
    child = MagicMock()
    dock_bar.childAt = MagicMock(return_value=child)
    ev = _drop(dock_bar, [p])
    dock_bar.pin_app.assert_called_once_with(str(p), 1)
    child.dropEvent.assert_not_called()
    assert ev.isAccepted()


def test_duplicate_desktop_drop_unchanged(dock_bar, tmp_path):
    p = _desktop(tmp_path)
    dock_bar.config.pinned_apps = [str(p)]
    dock_bar.classify_drop = MagicMock(return_value=DropTarget("pinned", 0))
    _drop(dock_bar, [p])
    assert dock_bar.config.pinned_apps == [str(p)]
    dock_bar._persist.assert_not_called()


def test_desktop_parse_failure_leaves_config_and_logs_warning(
    dock_bar, tmp_path, caplog
):
    p = _desktop(tmp_path)
    dock_bar.classify_drop = MagicMock(return_value=DropTarget("pinned", 0))
    with patch("linxdock.desktop_entry.parse_desktop_file", return_value=None):
        with caplog.at_level(logging.WARNING):
            _drop(dock_bar, [p])
    assert dock_bar.config.pinned_apps == []
    dock_bar._persist.assert_not_called()
    assert any(
        r.levelno == logging.WARNING and str(p) in r.getMessage()
        for r in caplog.records
    )


# ------------------------ launch-with-file unchanged ----------------- #


def test_non_desktop_file_over_app_icon_still_routed_to_app_icon(dock_bar, tmp_path):
    f = tmp_path / "doc.txt"
    f.write_text("x")
    dock_bar.pin_app = MagicMock()
    dock_bar.add_home_folder = MagicMock()
    app_icon = MagicMock()
    app_icon.app_entry = MagicMock()
    dock_bar._icon_at = MagicMock(return_value=app_icon)
    dock_bar.childAt = MagicMock(return_value=app_icon)
    _drop(dock_bar, [f])
    app_icon.dropEvent.assert_called_once()
    dock_bar.pin_app.assert_not_called()
    dock_bar.add_home_folder.assert_not_called()
