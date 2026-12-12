"""Tests for the trash dock icon and its async scanner thread.

Headless-safe: QT_QPA_PLATFORM=offscreen, filesystem and subprocess mocked.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path
from typing import ClassVar
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QMimeData, Qt, QUrl
from PyQt6.QtWidgets import QMenu, QWidget

from linxdock.config import DockConfig
from linxdock.trash_icon import TrashIcon
from linxdock.trash_scanner_thread import TrashScannerThread

# ------------------------------------------------------------------ #
# Fake scanner thread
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
    """Stands in for TrashScannerThread inside linxdock.trash_icon."""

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
    """Redirect Path.home() to a temporary directory."""
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    return tmp_path


@pytest.fixture
def fake_scanner(monkeypatch):
    """Replace the real scanner thread inside trash_icon with FakeScanner."""
    FakeScanner.instances = []
    monkeypatch.setattr("linxdock.trash_icon.TrashScannerThread", FakeScanner)
    return FakeScanner


@pytest.fixture
def config():
    return DockConfig(icon_size=48)


@pytest.fixture
def trash_icon(qapp_session, home, fake_scanner, config):
    icon = TrashIcon(config)
    yield icon
    icon.close()
    icon.deleteLater()


# ------------------------------------------------------------------ #
# TrashScannerThread (real class, run synchronously)
# ------------------------------------------------------------------ #


class _Recorder:
    def __init__(self):
        self.values = []

    def __call__(self, value):
        self.values.append(value)


@pytest.mark.parametrize(
    "files,expected_empty",
    [
        ([], True),  # empty trash
        (["a.txt"], False),  # one item
        (["a.txt", "b.txt"], False),  # several items
    ],
)
def test_scanner_reports_emptiness(tmp_path, files, expected_empty):
    trash = tmp_path / "files"
    trash.mkdir(parents=True)
    for f in files:
        (trash / f).write_text("x")
    rec = _Recorder()
    t = TrashScannerThread(trash_path=trash)
    t.scan_complete.connect(rec)
    t.run()  # run synchronously on the test thread
    assert rec.values == [expected_empty]


def test_scanner_missing_dir_is_empty(tmp_path):
    rec = _Recorder()
    t = TrashScannerThread(trash_path=tmp_path / "does-not-exist")
    t.scan_complete.connect(rec)
    t.run()
    assert rec.values == [True]


def test_scanner_oserror_falls_back_to_empty(tmp_path):
    # A regular file where a directory is expected -> iterdir() raises OSError
    bad = tmp_path / "not-a-dir"
    bad.write_text("x")
    rec = _Recorder()
    t = TrashScannerThread(trash_path=bad)
    t.scan_complete.connect(rec)
    t.run()
    assert rec.values == [True]


def test_scanner_default_scans_all_trash_dirs(tmp_path, monkeypatch):
    # Default scanner checks the home trash AND per-volume .Trash-$uid dirs.
    import os

    from linxdock import trash_dirs

    home_trash = tmp_path / "home/Trash"
    (home_trash / "files").mkdir(parents=True)
    vol = tmp_path / "vol"
    (vol / f".Trash-{os.getuid()}/files").mkdir(parents=True)
    monkeypatch.setattr(trash_dirs, "home_trash", lambda: home_trash)
    monkeypatch.setattr(trash_dirs, "_mount_points", lambda: [vol])

    t = TrashScannerThread()
    assert t._trash_path is None
    assert t._scan() is True
    (vol / f".Trash-{os.getuid()}/files/doc.txt").write_text("x")
    assert t._scan() is False
    assert trash_dirs.empty_all_trash() == []
    assert t._scan() is True


# ------------------------------------------------------------------ #
# TrashIcon construction and state
# ------------------------------------------------------------------ #


def test_trash_icon_construction(trash_icon, fake_scanner):
    assert trash_icon.objectName() == "TrashIcon"
    assert trash_icon.is_trash_empty() is True  # initial state
    assert len(fake_scanner.instances) >= 1  # initial scan started


def test_scan_complete_updates_state(trash_icon, fake_scanner):
    scanner = fake_scanner.instances[-1]
    scanner.scan_complete.emit(False)
    assert trash_icon.is_trash_empty() is False
    scanner.scan_complete.emit(True)
    assert trash_icon.is_trash_empty() is True


def test_update_icon_replaces_running_scanner(trash_icon, fake_scanner):
    first = fake_scanner.instances[-1]
    first._running = True
    trash_icon.update_icon()
    assert first.quit_called  # in-flight scan was cancelled
    assert fake_scanner.instances[-1] is not first  # new scan started


# ------------------------------------------------------------------ #
# move_files_to_trash
# ------------------------------------------------------------------ #


def _gio_result(returncode=0, stderr=""):
    m = Mock()
    m.returncode = returncode
    m.stderr = stderr
    return m


def _patch_file_ops(monkeypatch, results_by_path):
    """Patch move_to_trash + _report_trash_failures.

    *results_by_path* maps path string -> ok bool.
    """
    from linxdock.file_ops import Result
    from pathlib import Path

    monkeypatch.setattr(
        "linxdock.trash_icon.TrashIcon._report_trash_failures",
        lambda self, failures: None,
    )

    def fake_move_to_trash(paths):
        return [
            Result(path=Path(p), ok=results_by_path.get(str(p), True)) for p in paths
        ]

    monkeypatch.setattr("linxdock.file_ops.move_to_trash", fake_move_to_trash)


def test_move_files_to_trash_emits_signal(trash_icon, monkeypatch):
    _patch_file_ops(monkeypatch, {"/tmp/a.txt": True, "/tmp/b.txt": True})
    emitted = []
    trash_icon.files_trashed.connect(lambda paths: emitted.append(paths))
    trash_icon.move_files_to_trash(["/tmp/a.txt", "/tmp/b.txt"])
    assert emitted == [["/tmp/a.txt", "/tmp/b.txt"]]


def test_move_files_to_trash_skips_failures(trash_icon, monkeypatch):
    _patch_file_ops(monkeypatch, {"/bad": False, "/good": True})
    emitted = []
    trash_icon.files_trashed.connect(lambda paths: emitted.append(paths))
    trash_icon.move_files_to_trash(["/bad", "/good"])
    assert emitted == [["/good"]]


def test_move_files_to_trash_no_gio(trash_icon, monkeypatch):
    # Simulate total failure (all paths fail) — signal never emitted.
    _patch_file_ops(monkeypatch, {"/a": False})
    emitted = []
    trash_icon.files_trashed.connect(lambda paths: emitted.append(paths))
    trash_icon.move_files_to_trash(["/a"])
    assert emitted == []


# ------------------------------------------------------------------ #
# Drag & drop / unpin
# ------------------------------------------------------------------ #


def _drag_enter_event(urls=None, fmt=None):
    mime = QMimeData()
    if urls:
        mime.setUrls([QUrl.fromLocalFile(u) for u in urls])
    if fmt:
        mime.setData(fmt, b"x")
    from PyQt6.QtCore import QPoint
    from PyQt6.QtGui import QDragEnterEvent

    ev = QDragEnterEvent(
        QPoint(5, 5),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    # Keep the QMimeData alive as long as the event; Qt does not own it.
    ev._mime_ref = mime
    return ev


def test_drag_enter_accepts_file_urls(trash_icon):
    ev = _drag_enter_event(urls=["/tmp/a.txt"])
    trash_icon.dragEnterEvent(ev)
    assert trash_icon.drag_hover is True
    assert ev.isAccepted()


def test_drag_enter_ignores_unrelated_mimes(trash_icon):
    ev = _drag_enter_event()
    trash_icon.dragEnterEvent(ev)
    assert trash_icon.drag_hover is False


def test_unpin_app_delegates_to_dock_bar(qapp_session, home, fake_scanner, config):
    class FakeDockBar(QWidget):
        pass

    parent = FakeDockBar()
    parent.unpin_app = Mock()
    icon = TrashIcon(config)
    icon.setParent(parent)
    icon.unpin_app("/usr/share/applications/app.desktop")
    parent.unpin_app.assert_called_once_with("/usr/share/applications/app.desktop")
    icon.close()
    icon.deleteLater()
    parent.close()
    parent.deleteLater()


# ------------------------------------------------------------------ #
# Context menu
# ------------------------------------------------------------------ #


@pytest.mark.parametrize("is_empty,enabled", [(True, False), (False, True)])
def test_trash_context_menu_enable_state(
    trash_icon, fake_scanner, monkeypatch, is_empty, enabled
):
    from linxdock import context_menu as cm

    monkeypatch.setattr("linxdock.layer_shell.layer_shell_active", lambda: False)
    fake_scanner.instances[-1].scan_complete.emit(is_empty)
    menu = cm.create_trash_context_menu(trash_icon)
    assert isinstance(menu, QMenu)
    actions = {a.text(): a for a in menu.actions() if a.text()}
    assert "Open in Files" in actions
    assert "Empty Trash" in actions
    assert actions["Empty Trash"].isEnabled() is enabled
    menu.close()
    menu.deleteLater()


# ------------------------------------------------------------------ #
# open_trash / empty_trash
# ------------------------------------------------------------------ #


def test_open_trash_uses_open_uri(trash_icon, monkeypatch):
    open_uri = Mock(return_value=True)
    monkeypatch.setattr("linxdock.file_manager.open_uri", open_uri)
    trash_icon.open_trash()
    open_uri.assert_called_once_with("trash:///")


def test_open_in_files_menu_item_calls_open_uri(trash_icon, monkeypatch):
    from linxdock import context_menu as cm

    monkeypatch.setattr("linxdock.layer_shell.layer_shell_active", lambda: False)
    open_uri = Mock(return_value=True)
    monkeypatch.setattr("linxdock.file_manager.open_uri", open_uri)
    menu = cm.create_trash_context_menu(trash_icon)
    next(a for a in menu.actions() if a.text() == "Open in Files").trigger()
    open_uri.assert_called_once_with("trash:///")
    menu.close()
    menu.deleteLater()


def test_open_uri_falls_back_to_gio_open_then_xdg_open(monkeypatch):
    from linxdock import file_manager

    monkeypatch.setattr(file_manager, "_open_with_gio_handler", lambda uri: False)
    popen = Mock(side_effect=[FileNotFoundError, Mock()])
    monkeypatch.setattr(file_manager.subprocess, "Popen", popen)
    monkeypatch.setenv("QT_WAYLAND_SHELL_INTEGRATION", "layer-shell")
    assert file_manager.open_uri("trash:///") is True
    assert popen.call_args_list[0][0][0] == ["gio", "open", "trash:///"]
    assert popen.call_args_list[1][0][0] == ["xdg-open", "trash:///"]
    assert "QT_WAYLAND_SHELL_INTEGRATION" not in popen.call_args[1]["env"]


def test_open_uri_returns_false_when_nothing_available(monkeypatch):
    from linxdock import file_manager

    monkeypatch.setattr(file_manager, "_open_with_gio_handler", lambda uri: False)
    monkeypatch.setattr(
        file_manager.subprocess, "Popen", Mock(side_effect=FileNotFoundError)
    )
    assert file_manager.open_uri("trash:///") is False


def test_empty_trash_direct_uses_gio(trash_icon, monkeypatch):
    run = Mock(return_value=_gio_result(0))
    monkeypatch.setattr("linxdock.trash_icon.subprocess.run", run)
    trash_icon._do_empty_trash_direct()
    run.assert_called_once()
    assert run.call_args[0][0][:3] == ["gio", "trash", "--empty"]


def test_empty_trash_direct_manual_fallback(trash_icon, home, monkeypatch):
    # gio missing -> manual deletion of $HOME/.local/share/Trash/{files,info}
    trash = home / ".local/share/Trash"
    for sub in ("files", "info"):
        (trash / sub).mkdir(parents=True, exist_ok=True)
    (trash / "files" / "item.txt").write_text("x")
    (trash / "files" / "dir").mkdir()
    (trash / "files" / "dir" / "inner").write_text("y")
    (trash / "info" / "item.txt.trashinfo").write_text("z")

    monkeypatch.setattr(
        "linxdock.trash_icon.subprocess.run",
        Mock(side_effect=FileNotFoundError("gio")),
    )
    trash_icon._do_empty_trash_direct()

    assert not any((trash / "files").iterdir())
    assert not any((trash / "info").iterdir())


# ------------------------------------------------------------------ #
# test_move_to_trash (task 4.2.13)
# ------------------------------------------------------------------ #


def test_move_to_trash_success(trash_icon, monkeypatch):
    """All files trashed successfully -> signal emitted with every path."""
    _patch_file_ops(monkeypatch, {"/tmp/one.txt": True, "/tmp/two.txt": True})
    emitted = []
    trash_icon.files_trashed.connect(lambda paths: emitted.append(paths))

    trash_icon.move_files_to_trash(["/tmp/one.txt", "/tmp/two.txt"])

    assert emitted == [["/tmp/one.txt", "/tmp/two.txt"]]


def test_move_to_trash_mixed_success_failure(trash_icon, monkeypatch):
    """Failure path: only successfully trashed files are reported."""
    _patch_file_ops(monkeypatch, {"/ok1": True, "/bad": False, "/ok2": True})
    emitted = []
    trash_icon.files_trashed.connect(lambda paths: emitted.append(paths))
    trash_icon.move_files_to_trash(["/ok1", "/bad", "/ok2"])
    assert emitted == [["/ok1", "/ok2"]]


def test_move_to_trash_timeout_emits_nothing(trash_icon, monkeypatch):
    """Failure path: all failing -> no signal emitted."""
    _patch_file_ops(monkeypatch, {"/slow": False})
    emitted = []
    trash_icon.files_trashed.connect(lambda paths: emitted.append(paths))
    trash_icon.move_files_to_trash(["/slow"])
    assert emitted == []


def test_move_to_trash_refreshes_count(trash_icon, fake_scanner, monkeypatch):
    """Count refresh: after files are trashed the trash directory watcher
    fires and a fresh scan is started, updating the emptiness state."""
    _patch_file_ops(monkeypatch, {"/a": True})
    trash_icon.move_files_to_trash(["/a"])

    scans_before = len(fake_scanner.instances)
    # Simulate the QFileSystemWatcher firing on the trash directory.
    trash_icon.trash_watcher.directoryChanged.emit("/whatever")
    assert len(fake_scanner.instances) == scans_before + 1
    # The new scan's result updates the cached state.
    fake_scanner.instances[-1].scan_complete.emit(False)
    assert trash_icon.is_trash_empty() is False


def test_move_to_trash_via_drop_event(trash_icon, monkeypatch):
    """Dropping file URLs routes through move_files_to_trash."""
    calls = []
    monkeypatch.setattr(
        TrashIcon, "move_files_to_trash", lambda self, paths: calls.append(paths)
    )
    ev = _drop_event(urls=["/tmp/a.txt", "/tmp/b.txt"])
    trash_icon.dropEvent(ev)
    assert calls == [[Path("/tmp/a.txt"), Path("/tmp/b.txt")]]
    assert ev.isAccepted()


def _drop_event(urls=None):
    mime = QMimeData()
    if urls:
        mime.setUrls([QUrl.fromLocalFile(u) for u in urls])
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QDropEvent

    ev = QDropEvent(
        QPointF(5, 5),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    ev._mime_ref = mime
    return ev


def test_move_files_to_trash_never_shows_dialog(trash_icon, monkeypatch):
    """Req 7.1: no QMessageBox is created or executed on a successful trash."""
    from PyQt6.QtWidgets import QMessageBox

    _patch_file_ops(monkeypatch, {"/tmp/a.txt": True})

    def boom(*a, **k):
        raise AssertionError("dialog shown")

    monkeypatch.setattr(QMessageBox, "exec", boom)
    monkeypatch.setattr(QMessageBox, "show", boom)
    trash_icon.move_files_to_trash(["/tmp/a.txt"])
