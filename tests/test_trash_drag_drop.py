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

# Helper: suppress the confirmation dialog and delegate to file_ops.move_to_trash.
# The implementation uses QFile.moveToTrash via file_ops; tests use real tmp files
# so QFile.moveToTrash succeeds.  confirm_move is patched to avoid a blocking dialog
# (DockConfig.confirm_trash_drop defaults to True).


def _patch_confirm(monkeypatch, answer=True):
    monkeypatch.setattr("linxdock.file_ops.confirm_move", lambda *a, **k: answer)
    # Silence the failure-report dialog so tests with nonexistent paths don't block.
    monkeypatch.setattr(
        "linxdock.trash_icon.TrashIcon._report_trash_failures",
        lambda self, failures: None,
    )


def test_drop_single_file_trashes_via_gio(trash_icon, tmp_path, monkeypatch):
    # Named for historical continuity; now exercises QFile.moveToTrash path.
    f = tmp_path / "a.txt"
    f.write_text("x")
    _patch_confirm(monkeypatch)

    emitted = []
    trash_icon.files_trashed.connect(lambda paths: emitted.append(paths))

    trash_icon.dropEvent(_drop(_mime_with_urls([str(f)])))

    assert emitted == [[str(f)]]
    assert trash_icon.drag_hover is False  # hover cleared after drop


def test_drop_multiple_files_all_trashed(trash_icon, tmp_path, monkeypatch):
    files = []
    for name in ("a.txt", "b.txt", "c.txt"):
        p = tmp_path / name
        p.write_text("x")
        files.append(p)
    _patch_confirm(monkeypatch)

    emitted = []
    trash_icon.files_trashed.connect(lambda paths: emitted.append(paths))

    trash_icon.dropEvent(_drop(_mime_with_urls([str(p) for p in files])))

    assert emitted == [[str(p) for p in files]]


def test_drop_nonexistent_path_not_trashed(trash_icon, tmp_path, monkeypatch):
    _patch_confirm(monkeypatch)

    emitted = []
    trash_icon.files_trashed.connect(lambda paths: emitted.append(paths))

    missing = str(tmp_path / "missing.txt")
    trash_icon.dropEvent(_drop(_mime_with_urls([missing])))

    assert emitted == []  # QFile.moveToTrash reports failure; signal not emitted


def test_drop_mixed_existing_and_missing_files(trash_icon, tmp_path, monkeypatch):
    good = tmp_path / "good.txt"
    good.write_text("x")
    bad = str(tmp_path / "missing.txt")
    _patch_confirm(monkeypatch)

    emitted = []
    trash_icon.files_trashed.connect(lambda paths: emitted.append(paths))

    trash_icon.dropEvent(_drop(_mime_with_urls([bad, str(good)])))

    assert emitted == [[str(good)]]  # only the existing file made it


def test_drop_remote_url_yields_empty_local_path_ignored(
    trash_icon, tmp_path, monkeypatch
):
    # https URL -> isLocalFile() == False -> filtered before move_files_to_trash
    _patch_confirm(monkeypatch)

    emitted = []
    trash_icon.files_trashed.connect(lambda paths: emitted.append(paths))

    mime = QMimeData()
    mime.setUrls([QUrl("https://example.com/file.txt")])
    trash_icon.dropEvent(_drop(mime))

    assert emitted == []


def test_drop_unrelated_mime_is_ignored(trash_icon, monkeypatch):
    ev = _drop(_mime_with_format("text/plain"))
    trash_icon.dropEvent(ev)

    assert not ev.isAccepted()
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


# ------------------------------------------------------------------ #
# Confirmation flow tests (Req 9.1 – 9.4)
# ------------------------------------------------------------------ #


def _make_drop_event(paths):
    """Build a QDropEvent carrying local file URLs for *paths*."""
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
    return ev


def _trash_icon_with_confirm(qapp_session, home, fake_scanner, confirm: bool):
    cfg = DockConfig(icon_size=48, confirm_trash_drop=confirm)
    icon = TrashIcon(cfg)
    return icon


@pytest.fixture
def trash_icon_confirm_on(qapp_session, home, fake_scanner):
    icon = _trash_icon_with_confirm(qapp_session, home, fake_scanner, confirm=True)
    yield icon
    icon.close()
    icon.deleteLater()


@pytest.fixture
def trash_icon_confirm_off(qapp_session, home, fake_scanner):
    icon = _trash_icon_with_confirm(qapp_session, home, fake_scanner, confirm=False)
    yield icon
    icon.close()
    icon.deleteLater()


def test_drop_with_confirmation_enabled_and_confirmed_trashes_files(
    trash_icon_confirm_on, tmp_path, monkeypatch
):
    """Req 9.1, 9.2: confirm dialog shown; on OK the files are trashed."""
    f = tmp_path / "file.txt"
    f.write_text("hello")

    from linxdock.file_ops import Result

    # Patch at the module level so the local import in move_files_to_trash picks it up.
    monkeypatch.setattr("linxdock.file_ops.confirm_move", lambda *a, **k: True)
    moved = []
    monkeypatch.setattr(
        "linxdock.file_ops.move_to_trash",
        lambda paths: (moved.extend(paths), [Result(path=p, ok=True) for p in paths])[
            1
        ],
    )

    emitted = []
    trash_icon_confirm_on.files_trashed.connect(lambda p: emitted.append(p))

    trash_icon_confirm_on.dropEvent(_make_drop_event([f]))

    assert Path(f) in moved
    assert emitted == [[str(f)]]


def test_drop_with_confirmation_enabled_and_cancelled_leaves_files(
    trash_icon_confirm_on, tmp_path, monkeypatch
):
    """Req 9.1, 9.3: confirm dialog shown; on Cancel nothing is trashed."""
    f = tmp_path / "file.txt"
    f.write_text("hello")

    monkeypatch.setattr("linxdock.file_ops.confirm_move", lambda *a, **k: False)
    move_called = []
    monkeypatch.setattr(
        "linxdock.file_ops.move_to_trash",
        lambda paths: move_called.extend(paths) or [],
    )

    emitted = []
    trash_icon_confirm_on.files_trashed.connect(lambda p: emitted.append(p))

    trash_icon_confirm_on.dropEvent(_make_drop_event([f]))

    assert move_called == []
    assert emitted == []
    assert f.exists()


def test_drop_with_confirmation_disabled_trashes_without_dialog(
    trash_icon_confirm_off, tmp_path, monkeypatch
):
    """Req 9.4: when confirm_trash_drop is False, move without asking."""
    f = tmp_path / "file.txt"
    f.write_text("hello")

    from linxdock.file_ops import Result

    confirm_called = []
    monkeypatch.setattr(
        "linxdock.file_ops.confirm_move",
        lambda *a, **k: confirm_called.append(True) or True,
    )
    moved = []
    monkeypatch.setattr(
        "linxdock.file_ops.move_to_trash",
        lambda paths: (moved.extend(paths), [Result(path=p, ok=True) for p in paths])[
            1
        ],
    )

    emitted = []
    trash_icon_confirm_off.files_trashed.connect(lambda p: emitted.append(p))

    trash_icon_confirm_off.dropEvent(_make_drop_event([f]))

    assert confirm_called == []  # dialog never shown
    assert Path(f) in moved  # but file was trashed
    assert emitted == [[str(f)]]
