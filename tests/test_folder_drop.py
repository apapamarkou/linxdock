"""Tests for external file drops on HomeDirFolderIcon (Req 10.1–10.6).
Headless-safe: QT_QPA_PLATFORM=offscreen.
Tests call _move_files_into directly to avoid PyQt6 QDropEvent-in-test issues.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path
from typing import ClassVar

import pytest
from PyQt6.QtCore import QEvent, QMimeData, QPointF, Qt, QUrl
from PyQt6.QtGui import QDropEvent

from linxdock.config import DockConfig
from linxdock.folder_icon import HomeDirFolderIcon

# ------------------------------------------------------------------ #
# Fake scanner thread
# ------------------------------------------------------------------ #


class FakeSignal:
    def __init__(self):
        self._slots = []

    def connect(self, slot):
        self._slots.append(slot)

    def emit(self, *args):
        for slot in list(self._slots):
            slot(*args)


class FakeScanner:
    instances: ClassVar[list] = []

    def __init__(self, folder_path, n=25):
        self.folder_path = folder_path
        self.scan_complete = FakeSignal()
        self.finished = FakeSignal()
        self._running = False
        FakeScanner.instances.append(self)

    def start(self):
        self._running = True

    def isRunning(self):
        return self._running

    def quit(self):
        self._running = False

    def wait(self, ms=None):
        return True

    def deleteLater(self):
        pass


# ------------------------------------------------------------------ #
# Helpers
# ------------------------------------------------------------------ #


def _make_drop_event(paths: list[Path]) -> QDropEvent:
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(p)) for p in paths])
    ev = QDropEvent(
        QPointF(5, 5),
        Qt.DropAction.CopyAction | Qt.DropAction.MoveAction,
        mime,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        QEvent.Type.Drop,
    )
    ev._mime_ref = mime  # prevent GC of mime before Qt processes the event
    return ev


def _make_icon(tmp_path, monkeypatch):
    FakeScanner.instances.clear()
    monkeypatch.setattr("linxdock.folder_icon.FolderScannerThread", FakeScanner)
    cfg = DockConfig(icon_size=32)
    dest = tmp_path / "dest"
    dest.mkdir()
    icon = HomeDirFolderIcon(str(dest), cfg)
    icon._refresh_timer.stop()
    return icon, dest


# ------------------------------------------------------------------ #
# Fixtures
# ------------------------------------------------------------------ #


@pytest.fixture
def icon_fixture(qapp_session, tmp_path, monkeypatch):
    icon, dest = _make_icon(tmp_path, monkeypatch)
    yield icon, dest
    icon.close()


# ------------------------------------------------------------------ #
# Req 10.1–10.3: file is moved into target
# ------------------------------------------------------------------ #


def test_drop_moves_file(icon_fixture, tmp_path):
    """File dropped onto HomeDirFolderIcon is moved into the target directory."""
    icon, dest = icon_fixture
    src = tmp_path / "src" / "report.txt"
    src.parent.mkdir()
    src.write_text("content")

    icon._move_files_into([src])

    assert (dest / "report.txt").exists()
    assert not src.exists()


# ------------------------------------------------------------------ #
# Req 10.5: collision – existing file not overwritten, conflict reported
# ------------------------------------------------------------------ #


def test_drop_collision_not_overwritten(icon_fixture, monkeypatch, tmp_path):
    """Req 10.5: file with same name in target is not overwritten."""
    icon, dest = icon_fixture
    src = tmp_path / "src" / "readme.md"
    src.parent.mkdir()
    src.write_text("new")
    existing = dest / "readme.md"
    existing.write_text("original")

    reported = []
    monkeypatch.setattr(icon, "_report_move_failures", lambda f: reported.extend(f))

    icon._move_files_into([src])

    assert existing.read_text() == "original"
    assert src.exists()
    assert len(reported) == 1
    assert "already exists" in reported[0].error


# ------------------------------------------------------------------ #
# Req 10.6: same-parent and self-drop silently ignored
# ------------------------------------------------------------------ #


def test_drop_same_parent_ignored(icon_fixture, monkeypatch):
    """Req 10.6: file already in the target folder is silently skipped."""
    icon, dest = icon_fixture
    file_in_dest = dest / "already_here.txt"
    file_in_dest.write_text("x")

    reported = []
    monkeypatch.setattr(icon, "_report_move_failures", lambda f: reported.extend(f))

    icon._move_files_into([file_in_dest])

    assert file_in_dest.exists()
    assert reported == []  # same-parent is not a user-visible failure


def test_drop_self_drop_ignored(icon_fixture, monkeypatch):
    """Req 10.6: dropping a folder onto itself is silently skipped."""
    icon, dest = icon_fixture

    reported = []
    monkeypatch.setattr(icon, "_report_move_failures", lambda f: reported.extend(f))

    icon._move_files_into([dest])

    assert dest.is_dir()
    assert reported == []


# ------------------------------------------------------------------ #
# dropEvent: non-local URIs silently ignored
# ------------------------------------------------------------------ #


def test_dropEvent_remote_url_ignored(icon_fixture):
    """Non-local (http) URLs are filtered out before _move_files_into is called."""
    icon, dest = icon_fixture
    mime = QMimeData()
    mime.setUrls([QUrl("https://example.com/file.txt")])
    ev = QDropEvent(
        QPointF(5, 5),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        QEvent.Type.Drop,
    )
    ev._mime_ref = mime
    icon.dropEvent(ev)
    assert list(dest.iterdir()) == []


# ------------------------------------------------------------------ #
# dropEvent: non-URL mime is ignored
# ------------------------------------------------------------------ #


def test_dropEvent_no_urls_ignored(icon_fixture):
    """dropEvent with no URLs calls event.ignore()."""
    icon, dest = icon_fixture
    mime = QMimeData()
    mime.setText("hello")
    ev = QDropEvent(
        QPointF(5, 5),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        QEvent.Type.Drop,
    )
    ev._mime_ref = mime
    icon.dropEvent(ev)
    assert list(dest.iterdir()) == []
