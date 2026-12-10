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


def _make_icon(tmp_path, monkeypatch, confirm_folder_drop=True):
    FakeScanner.instances.clear()
    monkeypatch.setattr("linxdock.folder_icon.FolderScannerThread", FakeScanner)
    cfg = DockConfig(icon_size=32, confirm_folder_drop=confirm_folder_drop)
    dest = tmp_path / "dest"
    dest.mkdir()
    icon = HomeDirFolderIcon(str(dest), cfg)
    icon._refresh_timer.stop()
    return icon, dest


# ------------------------------------------------------------------ #
# Fixtures
# ------------------------------------------------------------------ #


@pytest.fixture
def icon_confirm_on(qapp_session, tmp_path, monkeypatch):
    icon, dest = _make_icon(tmp_path, monkeypatch, confirm_folder_drop=True)
    yield icon, dest
    icon.close()


@pytest.fixture
def icon_confirm_off(qapp_session, tmp_path, monkeypatch):
    icon, dest = _make_icon(tmp_path, monkeypatch, confirm_folder_drop=False)
    yield icon, dest
    icon.close()


# ------------------------------------------------------------------ #
# Req 10.1–10.3: confirmation shown/skipped, confirmed moves, cancel keeps files
# ------------------------------------------------------------------ #


def test_drop_confirm_on_and_confirmed_moves_file(
    icon_confirm_on, monkeypatch, tmp_path
):
    """Req 10.1, 10.2: confirm dialog shown; on OK file is moved into target."""
    import linxdock.folder_icon as _fi

    icon, dest = icon_confirm_on
    src = tmp_path / "src" / "report.txt"
    src.parent.mkdir()
    src.write_text("content")

    monkeypatch.setattr(_fi.file_ops, "confirm_move", lambda *a, **k: True)

    # Test through _move_files_into to avoid QDropEvent segfault in test harness
    icon._move_files_into([src])

    assert (dest / "report.txt").exists()
    assert not src.exists()


def test_drop_confirm_on_and_cancelled_leaves_file(
    icon_confirm_on, monkeypatch, tmp_path
):
    """Req 10.1, 10.3: confirm dialog shown; on Cancel file is NOT moved."""
    import linxdock.folder_icon as _fi

    icon, dest = icon_confirm_on
    src = tmp_path / "src" / "report.txt"
    src.parent.mkdir()
    src.write_text("content")

    monkeypatch.setattr(_fi.file_ops, "confirm_move", lambda *a, **k: False)

    icon._move_files_into([src])

    assert src.exists()
    assert not (dest / "report.txt").exists()


def test_drop_confirm_off_moves_without_dialog(icon_confirm_off, monkeypatch, tmp_path):
    """Req 10.4: when confirm_folder_drop is False, move without asking."""
    import linxdock.folder_icon as _fi

    icon, dest = icon_confirm_off
    src = tmp_path / "src" / "data.csv"
    src.parent.mkdir()
    src.write_text("a,b")

    confirm_called = []
    monkeypatch.setattr(
        _fi.file_ops,
        "confirm_move",
        lambda *a, **k: confirm_called.append(True) or True,
    )

    icon._move_files_into([src])

    assert confirm_called == []
    assert (dest / "data.csv").exists()
    assert not src.exists()


# ------------------------------------------------------------------ #
# Req 10.5: collision – existing file not overwritten, conflict reported
# ------------------------------------------------------------------ #


def test_drop_collision_not_overwritten(icon_confirm_off, monkeypatch, tmp_path):
    """Req 10.5: file with same name in target is not overwritten."""
    icon, dest = icon_confirm_off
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


def test_drop_same_parent_ignored(icon_confirm_off, monkeypatch):
    """Req 10.6: file already in the target folder is silently skipped."""
    icon, dest = icon_confirm_off
    file_in_dest = dest / "already_here.txt"
    file_in_dest.write_text("x")

    reported = []
    monkeypatch.setattr(icon, "_report_move_failures", lambda f: reported.extend(f))

    icon._move_files_into([file_in_dest])

    assert file_in_dest.exists()
    assert reported == []  # same-parent is not a user-visible failure


def test_drop_self_drop_ignored(icon_confirm_off, monkeypatch):
    """Req 10.6: dropping a folder onto itself is silently skipped."""
    icon, dest = icon_confirm_off

    reported = []
    monkeypatch.setattr(icon, "_report_move_failures", lambda f: reported.extend(f))

    icon._move_files_into([dest])

    assert dest.is_dir()
    assert reported == []


# ------------------------------------------------------------------ #
# dropEvent: non-local URIs silently ignored
# ------------------------------------------------------------------ #


def test_dropEvent_remote_url_ignored(icon_confirm_off):
    """Non-local (http) URLs are filtered out before _move_files_into is called."""
    icon, dest = icon_confirm_off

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


def test_dropEvent_no_urls_ignored(icon_confirm_off):
    """dropEvent with no URLs calls event.ignore()."""
    icon, dest = icon_confirm_off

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


# ------------------------------------------------------------------ #
# Confirmation target label includes folder name (Req 10.1)
# ------------------------------------------------------------------ #


def test_confirm_move_called_with_target_label(icon_confirm_on, monkeypatch, tmp_path):
    """confirm_move receives a target_label containing the folder name."""
    import linxdock.folder_icon as _fi

    icon, dest = icon_confirm_on
    src = tmp_path / "src" / "file.txt"
    src.parent.mkdir()
    src.write_text("hi")

    captured = {}

    def fake_confirm(parent, paths, target_label):
        captured["target_label"] = target_label
        return False  # cancel so we don't need actual file move

    monkeypatch.setattr(_fi.file_ops, "confirm_move", fake_confirm)

    icon._move_files_into([src])

    assert dest.name in captured.get("target_label", "")
