"""Tests for external text/uri-list drops on AppIcon (Req 6.1–6.4).

Verifies:
- An external uri-list drop on AppIcon triggers launch_app with the local paths.
- Non-local URIs (http) are filtered out.
- The DockBar does NOT treat the drop as a reorder/pin action.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from unittest.mock import MagicMock, patch

from PyQt6.QtCore import QMimeData, QPointF, Qt, QUrl
from PyQt6.QtGui import QDragEnterEvent, QDropEvent
from PyQt6.QtCore import QPoint

from linxdock.app_icon import AppIcon
from linxdock.config import AppearanceConfig, DockConfig
from linxdock.desktop_entry import AppEntry

# ------------------------------------------------------------------ #
#  Helpers
# ------------------------------------------------------------------ #


def _make_config():
    return DockConfig(
        position="bottom",
        icon_size=48,
        zoom_enabled=False,
        appearance=AppearanceConfig(padding=8, icon_spacing=6),
        pinned_apps=[],
    )


def _make_app_entry(desktop_path: str = "/apps/test.desktop") -> AppEntry:
    entry = MagicMock(spec=AppEntry)
    entry.name = "TestApp"
    entry.desktop_path = desktop_path
    entry.icon_name = "application-x-executable"
    entry.exec_cmd = "testapp %F"
    entry.is_running = False
    entry.is_folder = False
    entry.is_pinned = True
    entry.window_ids = []
    entry.badge_count = 0
    entry.progress = 0.0
    return entry


def _make_app_icon(qapp):
    config = _make_config()
    entry = _make_app_entry()
    with patch("linxdock.app_icon.get_icon") as mock_icon:
        mock_pix = MagicMock()
        mock_pix.rect.return_value = MagicMock()
        mock_pix.rect.return_value.center.return_value = MagicMock()
        mock_icon.return_value.pixmap.return_value = mock_pix
        icon = AppIcon(entry, config)
    return icon


def _url_drop_event(urls: list):
    """Build a QDropEvent carrying the given URLs."""
    mime = QMimeData()
    mime.setUrls(urls)
    ev = QDropEvent(
        QPointF(5, 5),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    ev._mime_ref = mime  # prevent GC
    return ev


def _url_drag_enter_event(urls: list):
    """Build a QDragEnterEvent carrying the given URLs."""
    mime = QMimeData()
    mime.setUrls(urls)
    ev = QDragEnterEvent(
        QPoint(5, 5),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    ev._mime_ref = mime
    return ev


# ------------------------------------------------------------------ #
#  dragEnterEvent
# ------------------------------------------------------------------ #


def test_drag_enter_accepts_local_file(qapp_session, tmp_path):
    """AppIcon accepts drag-enter for a local file uri-list."""
    icon = _make_app_icon(qapp_session)
    f = tmp_path / "doc.pdf"
    f.write_text("x")

    ev = _url_drag_enter_event([QUrl.fromLocalFile(str(f))])
    icon.dragEnterEvent(ev)

    assert ev.isAccepted(), "dragEnterEvent should accept local file drops"
    icon.close()
    icon.deleteLater()


def test_drag_enter_ignores_non_local_only(qapp_session):
    """AppIcon ignores drag-enter when only remote URLs are present."""
    icon = _make_app_icon(qapp_session)

    ev = _url_drag_enter_event([QUrl("https://example.com/file.txt")])
    icon.dragEnterEvent(ev)

    assert not ev.isAccepted(), "dragEnterEvent should ignore http-only drops"
    icon.close()
    icon.deleteLater()


def test_drag_enter_ignores_reorder_mime(qapp_session):
    """AppIcon ignores drag-enter for internal reorder mime (Req 6.4)."""
    icon = _make_app_icon(qapp_session)

    mime = QMimeData()
    mime.setData("application/x-linxdock-reorder", b"/apps/app.desktop")
    ev = QDragEnterEvent(
        QPoint(5, 5),
        Qt.DropAction.MoveAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    ev._mime_ref = mime
    icon.dragEnterEvent(ev)

    assert not ev.isAccepted(), "AppIcon must not accept internal reorder drags"
    icon.close()
    icon.deleteLater()


# ------------------------------------------------------------------ #
#  dropEvent — launch triggered with correct paths
# ------------------------------------------------------------------ #


def test_drop_local_files_calls_launch_app(qapp_session, tmp_path):
    """Req 6.1: dropping local files calls launch_app with those paths."""
    icon = _make_app_icon(qapp_session)

    f1 = tmp_path / "a.txt"
    f1.write_text("a")
    f2 = tmp_path / "b.txt"
    f2.write_text("b")

    launched_with = []
    icon.launch_app = lambda files=None: launched_with.append(files)

    ev = _url_drop_event([QUrl.fromLocalFile(str(f1)), QUrl.fromLocalFile(str(f2))])
    icon.dropEvent(ev)

    assert ev.isAccepted()
    assert launched_with == [
        [str(f1), str(f2)]
    ], f"Expected launch_app called with both paths, got {launched_with}"
    icon.close()
    icon.deleteLater()


def test_drop_filters_non_local_uris(qapp_session, tmp_path):
    """Req 6.3: non-local URIs are filtered; only local paths passed to launch_app."""
    icon = _make_app_icon(qapp_session)

    f = tmp_path / "local.txt"
    f.write_text("x")

    launched_with = []
    icon.launch_app = lambda files=None: launched_with.append(files)

    ev = _url_drop_event(
        [
            QUrl.fromLocalFile(str(f)),
            QUrl("https://example.com/remote.txt"),
        ]
    )
    icon.dropEvent(ev)

    assert ev.isAccepted()
    assert launched_with == [
        [str(f)]
    ], "Only the local path should be passed; remote URI must be filtered out"
    icon.close()
    icon.deleteLater()


def test_drop_all_remote_uris_ignored(qapp_session):
    """Req 6.3: when all URIs are remote, the drop is ignored and launch_app not called."""
    icon = _make_app_icon(qapp_session)

    launched_with = []
    icon.launch_app = lambda files=None: launched_with.append(files)

    ev = _url_drop_event([QUrl("https://example.com/remote.txt")])
    icon.dropEvent(ev)

    assert not ev.isAccepted()
    assert (
        launched_with == []
    ), "launch_app must not be called when no local paths remain"
    icon.close()
    icon.deleteLater()


# ------------------------------------------------------------------ #
#  DockBar routing: external drops do NOT trigger pin/reorder (Req 6.4)
# ------------------------------------------------------------------ #


def test_dockbar_routes_uri_drop_to_app_icon_not_as_pin(qapp_session, tmp_path):
    """Req 6.4: DockBar.dropEvent passes uri-list drop to AppIcon, not pin_app."""
    with patch("linxdock.dock_bar.parse_desktop_file", return_value=None):
        from linxdock.dock_bar import DockBar

    config = _make_config()
    bar = DockBar(None, config)

    # Set up a real AppIcon as the child the DockBar sees under the cursor.
    app_icon = _make_app_icon(qapp_session)
    app_icon.setParent(bar)
    app_icon.move(5, 5)
    app_icon.resize(48, 48)

    launched_with = []
    app_icon.launch_app = lambda files=None: launched_with.append(files)

    # Patch childAt to return our AppIcon
    bar.childAt = lambda pos: app_icon
    bar._icon_at = lambda x, y: None  # not trash
    bar.trash_icon = None

    f = tmp_path / "doc.txt"
    f.write_text("hello")

    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(f))])

    ev = QDropEvent(
        QPointF(5, 5),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    ev._mime_ref = mime

    pin_called = []
    bar.pin_app = lambda *a, **k: pin_called.append(a)
    bar.reorder_pinned_app = lambda *a, **k: pin_called.append(a)

    bar.dropEvent(ev)

    assert (
        pin_called == []
    ), "pin_app / reorder_pinned_app must NOT be called for external uri-list drops"
    assert launched_with == [
        [str(f)]
    ], f"AppIcon.launch_app should have been called, got {launched_with}"

    bar.close()
    bar.deleteLater()
