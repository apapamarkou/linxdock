"""Drag-and-drop tests for the trash icon (task 4.2.12).

Headless-safe: QT_QPA_PLATFORM=offscreen, gio subprocess mocked.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path
from typing import ClassVar
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QEvent, QMimeData, QPoint, QPointF, Qt, QUrl
from PyQt6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDragMoveEvent, QDropEvent

from linxdock.config import DockConfig
from linxdock.trash_icon import TrashIcon

# ------------------------------------------------------------------ #
# Fake scanner thread (same trick as test_trash_icon.py)
# ------------------------------------------------------------------ #


class FakeSignal:
    def __init__(self):
        self._slots = []

    def connect(self, slot):
        self._slots.append(slot)

    def disconnect(self):
        self._slots.clear()

    def emit(self, *args):
        for slot in list(self._slots):
            slot(*args)


class FakeScanner:
    instances: ClassVar[list] = []

    def __init__(self, trash_path=None):
        self.scan_complete = FakeSignal()
        self._running = False
        self.quit_called = False
        FakeScanner.instances.append(self)

    def start(self):
        self._running = True

    def isRunning(self):
        return self._running

    def quit(self):
        self.quit_called = True
        self._running = False

    def wait(self, ms=None):
        return True


# ------------------------------------------------------------------ #
# Fixtures
# ------------------------------------------------------------------ #


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    return tmp_path


@pytest.fixture
def fake_scanner(monkeypatch):
    FakeScanner.instances = []
    monkeypatch.setattr("linxdock.trash_icon.TrashScannerThread", FakeScanner)
    return FakeScanner


@pytest.fixture
def trash_icon(qapp_session, home, fake_scanner):
    icon = TrashIcon(DockConfig(icon_size=48))
    yield icon
    icon.close()
    icon.deleteLater()


# ------------------------------------------------------------------ #
# Event builders
# ------------------------------------------------------------------ #


def _mime_with_urls(urls):
    mime = QMimeData()
    if urls:
        mime.setUrls([QUrl.fromLocalFile(u) if isinstance(u, str) else u for u in urls])
    return mime


def _mime_with_format(fmt, payload=b"x"):
    mime = QMimeData()
    mime.setData(fmt, payload)
    return mime


def _drag_enter(mime):
    ev = QDragEnterEvent(
        QPoint(5, 5),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    ev._mime_ref = mime
    return ev


def _drag_move(mime):
    ev = QDragMoveEvent(
        QPoint(5, 5),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        QEvent.Type.DragMove,
    )
    ev._mime_ref = mime
    return ev


def _drop(mime):
    ev = QDropEvent(
        QPointF(5, 5),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    ev._mime_ref = mime
    return ev


def _gio_ok(returncode=0, stderr=""):
    m = Mock()
    m.returncode = returncode
    m.stderr = stderr
    return m


def _gio_like_run(tmp_path):
    """Mock subprocess.run standing in for `gio trash`.

    Returns 0 only when the path exists under tmp_path, mirroring gio's
    rejection of nonexistent/empty paths.
    """
    calls = []

    def run(cmd, *a, **k):
        calls.append(list(cmd))
        path = cmd[2] if len(cmd) > 2 else ""
        exists = bool(path) and (tmp_path / path).exists()
        return _gio_ok(0 if exists else 1, "" if exists else "No such file")

    run.calls = calls
    return run


# ------------------------------------------------------------------ #
# Accept-event handling
# ------------------------------------------------------------------ #


def test_drag_enter_accepts_local_file_url(trash_icon):
    ev = _drag_enter(_mime_with_urls(["/tmp/a.txt"]))
    trash_icon.dragEnterEvent(ev)
    assert ev.isAccepted()
    assert trash_icon.drag_hover is True


def test_drag_enter_accepts_reorder_mime(trash_icon):
    # Req 3.3: drag_hover is NOT set for reorder drags; the DockBar manages it
    # based on cursor-over-TrashIcon hit-test.
    ev = _drag_enter(_mime_with_format("application/x-linxdock-reorder"))
    trash_icon.dragEnterEvent(ev)
    assert ev.isAccepted()
    assert trash_icon.drag_hover is False


def test_drag_enter_rejects_no_mime(trash_icon):
    ev = _drag_enter(QMimeData())
    trash_icon.dragEnterEvent(ev)
    assert not ev.isAccepted()
    assert trash_icon.drag_hover is False


def test_drag_enter_rejects_text_only(trash_icon):
    ev = _drag_enter(_mime_with_format("text/plain"))
    trash_icon.dragEnterEvent(ev)
    assert not ev.isAccepted()


def test_drag_move_accepts(trash_icon):
    ev = _drag_move(_mime_with_urls(["/tmp/a.txt"]))
    trash_icon.dragMoveEvent(ev)
    assert ev.isAccepted()


def test_drag_leave_clears_hover(trash_icon):
    trash_icon.drag_hover = True
    trash_icon.dragLeaveEvent(QDragLeaveEvent())
    assert trash_icon.drag_hover is False


# ------------------------------------------------------------------ #
# dropEvent -> move-to-trash path
# ------------------------------------------------------------------ #


def test_drop_single_file_trashes_via_gio(trash_icon, tmp_path, monkeypatch):
    f = tmp_path / "a.txt"
    f.write_text("x")
    run = _gio_like_run(tmp_path)
    monkeypatch.setattr("linxdock.trash_icon.subprocess.run", run)

    emitted = []
    trash_icon.files_trashed.connect(lambda paths: emitted.append(paths))

    trash_icon.dropEvent(_drop(_mime_with_urls([str(f)])))

    assert run.calls == [["gio", "trash", str(f)]]
    assert emitted == [[str(f)]]
    assert trash_icon.drag_hover is False  # hover cleared after drop


def test_drop_multiple_files_all_trashed(trash_icon, tmp_path, monkeypatch):
    files = []
    for name in ("a.txt", "b.txt", "c.txt"):
        p = tmp_path / name
        p.write_text("x")
        files.append(p)
    run = _gio_like_run(tmp_path)
    monkeypatch.setattr("linxdock.trash_icon.subprocess.run", run)

    emitted = []
    trash_icon.files_trashed.connect(lambda paths: emitted.append(paths))

    trash_icon.dropEvent(_drop(_mime_with_urls([str(p) for p in files])))

    assert [c[2] for c in run.calls] == [str(p) for p in files]
    assert emitted == [[str(p) for p in files]]


def test_drop_nonexistent_path_not_trashed(trash_icon, tmp_path, monkeypatch):
    run = _gio_like_run(tmp_path)
    monkeypatch.setattr("linxdock.trash_icon.subprocess.run", run)

    emitted = []
    trash_icon.files_trashed.connect(lambda paths: emitted.append(paths))

    missing = str(tmp_path / "missing.txt")
    trash_icon.dropEvent(_drop(_mime_with_urls([missing])))

    assert run.calls == [["gio", "trash", missing]]  # gio consulted
    assert emitted == []  # but nothing reported trashed


def test_drop_mixed_existing_and_missing_files(trash_icon, tmp_path, monkeypatch):
    good = tmp_path / "good.txt"
    good.write_text("x")
    bad = str(tmp_path / "missing.txt")
    run = _gio_like_run(tmp_path)
    monkeypatch.setattr("linxdock.trash_icon.subprocess.run", run)

    emitted = []
    trash_icon.files_trashed.connect(lambda paths: emitted.append(paths))

    trash_icon.dropEvent(_drop(_mime_with_urls([bad, str(good)])))

    assert emitted == [[str(good)]]  # only the existing file made it


def test_drop_remote_url_yields_empty_local_path_ignored(
    trash_icon, tmp_path, monkeypatch
):
    # http URL -> toLocalFile() == "" -> gio cannot resolve it
    run = _gio_like_run(tmp_path)
    monkeypatch.setattr("linxdock.trash_icon.subprocess.run", run)

    emitted = []
    trash_icon.files_trashed.connect(lambda paths: emitted.append(paths))

    mime = QMimeData()
    mime.setUrls([QUrl("https://example.com/file.txt")])
    trash_icon.dropEvent(_drop(mime))

    assert emitted == []


def test_drop_unrelated_mime_is_ignored(trash_icon, monkeypatch):
    run = Mock()
    monkeypatch.setattr("linxdock.trash_icon.subprocess.run", run)

    ev = _drop(_mime_with_format("text/plain"))
    trash_icon.dropEvent(ev)

    assert not ev.isAccepted()
    run.assert_not_called()
    assert trash_icon.drag_hover is False


def test_drop_reorder_mime_unpins_app(qapp_session, home, fake_scanner, trash_icon):
    from PyQt6.QtWidgets import QWidget

    class FakeDockBar(QWidget):
        pass

    parent = FakeDockBar()
    parent.unpin_app = Mock()
    trash_icon.setParent(parent)
    ev = _drop(
        _mime_with_format("application/x-linxdock-reorder", b"/apps/app.desktop")
    )
    trash_icon.dropEvent(ev)
    assert ev.isAccepted()
    parent.unpin_app.assert_called_once_with("/apps/app.desktop")
    assert trash_icon.drag_hover is False
    parent.close()
    parent.deleteLater()


def test_drop_clears_hover_state_even_when_ignored(trash_icon, monkeypatch):
    monkeypatch.setattr("linxdock.trash_icon.subprocess.run", Mock())
    trash_icon.drag_hover = True
    trash_icon.dropEvent(_drop(QMimeData()))
    assert trash_icon.drag_hover is False
