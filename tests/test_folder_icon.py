"""Tests for folder dock icons (app-folder and home-directory folder).

Headless-safe: QT_QPA_PLATFORM=offscreen, Qt widgets and the scanner
thread mocked where practical.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import time
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QEvent, QMimeData, QPointF, Qt, QUrl
from PyQt6.QtGui import QDropEvent
from PyQt6.QtWidgets import QWidget

from linxdock.config import DockConfig
from linxdock.folder_icon import FolderIcon, HomeDirFolderIcon, _find_dock_bar

# ------------------------------------------------------------------ #
# Fake scanner thread (stands in for FolderScannerThread)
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
        self.quit_called = True
        self._running = False

    def wait(self, ms=None):
        return True

    def deleteLater(self):
        pass


# ------------------------------------------------------------------ #
# Fake popup content widgets
# ------------------------------------------------------------------ #


class FakePopup:
    """Mimics the popup widgets used by the folder icons."""

    created: ClassVar[list] = []

    def __init__(self, parent, apps, config, *args):
        self.parent = parent
        self.apps = apps
        self._visible = False
        self.move_args = None
        self.shown = False
        FakePopup.created.append(self)

    def isVisible(self):
        return self._visible

    def show(self):
        self.shown = True
        self._visible = True

    def close(self):
        self._visible = False
        self.closed = True

    def move(self, x, y):
        self.move_args = (x, y)

    def height(self):
        return 100

    def width(self):
        return 100

    def adjustSize(self):
        pass


class FakeOverlayAnim:
    """Records _animate_popup_show/_animate_popup_hide calls."""

    def __init__(self):
        self.shown = []
        self.hid = []

    def show(self, widget, duration=None):
        self.shown.append(widget)

    def hide(self, widget, on_finished, duration=None):
        self.hid.append(widget)
        on_finished()


# ------------------------------------------------------------------ #
# Fixtures
# ------------------------------------------------------------------ #


@pytest.fixture
def config():
    return DockConfig(icon_size=32)


@pytest.fixture
def fake_scanner(monkeypatch):
    """Patch FolderScannerThread inside linxdock.folder_icon with FakeScanner."""
    FakeScanner.instances.clear()
    monkeypatch.setattr("linxdock.folder_icon.FolderScannerThread", FakeScanner)
    return FakeScanner


@pytest.fixture
def native_mode(monkeypatch):
    """Force the non-layer-shell (native window) code paths."""
    monkeypatch.setattr("linxdock.layer_shell.layer_shell_active", lambda: False)


@pytest.fixture
def fake_anim(monkeypatch):
    anim = FakeOverlayAnim()
    monkeypatch.setattr("linxdock.folder_icon._animate_popup_show", anim.show)
    monkeypatch.setattr("linxdock.folder_icon._animate_popup_hide", anim.hide)
    return anim


@pytest.fixture
def home_icon(qapp_session, config, fake_scanner, monkeypatch):
    """Build a HomeDirFolderIcon over a temp directory."""
    icon = HomeDirFolderIcon("/tmp", config, view_type="grid")
    yield icon
    icon._refresh_timer.stop()
    icon._stop_scanner()
    icon.close()


@pytest.fixture
def fake_dock_bar(qapp_session, config):
    """A plain QWidget masquerading as the DockBar."""
    bar = QWidget()
    bar._icon_slots = []
    bar.config = config
    bar.config.pinned_folders = {"Utils": []}
    bar.add_app_to_folder = Mock()
    bar.remove_folder = Mock()
    bar.remove_home_folder = Mock()
    bar.add_app_to_folder.side_effect = lambda name, path: bar.config.pinned_folders[  # noqa: F821
        name
    ].append(path)
    yield bar
    bar.close()
    del bar


def make_app(name="FooBar", desktop_path="/usr/share/applications/foo.desktop"):
    return SimpleNamespace(
        name=name,
        desktop_path=desktop_path,
        icon_name="foo",
        exec_cmd="foo --run",
    )


def make_drop_event(mime: QMimeData, pos=(10, 10)) -> QDropEvent:
    ev = QDropEvent(
        QPointF(*pos),
        Qt.DropAction.CopyAction | Qt.DropAction.MoveAction,
        mime,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        QEvent.Type.Drop,
    )
    return ev


# ------------------------------------------------------------------ #
# FolderIcon (app folder)
# ------------------------------------------------------------------ #


class TestFolderIcon:
    def test_construction(self, qapp_session, config):
        icon = FolderIcon("Utils", ["/apps/a.desktop"], config)
        assert icon.name == "Utils"
        assert icon.children == ["/apps/a.desktop"]
        assert icon.popup is None
        assert icon.objectName() == "FolderIcon"
        assert icon.width() == config.icon_size
        assert icon.height() == config.icon_size
        assert icon.toolTip() == "Utils"
        assert icon.acceptDrops()
        icon.close()

    def test_show_popup_creates_popup(
        self, qapp_session, config, monkeypatch, fake_anim, native_mode
    ):
        FakePopup.created.clear()
        app = make_app()
        monkeypatch.setattr(
            "linxdock.folder_icon.parse_desktop_file",
            lambda p: app if p == "/apps/a.desktop" else None,
        )
        monkeypatch.setattr("linxdock.folder_icon.FolderPopup", FakePopup)

        icon = FolderIcon("Utils", ["/apps/a.desktop", "/apps/bad.desktop"], config)
        icon.show()

        icon.show_popup()

        assert isinstance(icon.popup, FakePopup)
        assert len(FakePopup.created) == 1
        # Invalid desktop entries are filtered out of the popup
        assert icon.popup.apps == [app]
        assert icon.popup.shown
        assert len(fake_anim.shown) == 1
        icon.close()

    def test_toggle_popup_closes_when_visible(
        self, qapp_session, config, monkeypatch, fake_anim, native_mode
    ):
        monkeypatch.setattr("linxdock.folder_icon.parse_desktop_file", lambda p: None)
        monkeypatch.setattr("linxdock.folder_icon.FolderPopup", FakePopup)

        icon = FolderIcon("Empty", [], config)
        icon.show()
        icon.show_popup()
        popup = icon.popup
        assert popup is not None

        popup._visible = True  # simulate visible popup
        icon.toggle_popup()
        assert icon.popup is None
        assert popup.closed
        icon.close()

    def test_left_click_toggles_popup(self, qapp_session, config, monkeypatch):
        icon = FolderIcon("Utils", [], config)
        toggled = Mock()
        monkeypatch.setattr(icon, "toggle_popup", toggled)
        from PyQt6.QtTest import QTest

        QTest.mouseRelease(icon, Qt.MouseButton.LeftButton)
        toggled.assert_called_once()
        icon.close()

    def test_drop_event_adds_app(self, qapp_session, config, fake_dock_bar):
        icon = FolderIcon("Utils", [], config)
        icon.setParent(fake_dock_bar)

        mime = QMimeData()
        mime.setData(
            "application/x-linxpad-desktop-path",
            b"/apps/new.desktop",
        )
        event = make_drop_event(mime)
        icon.dropEvent(event)

        fake_dock_bar.add_app_to_folder.assert_called_once_with(
            "Utils", "/apps/new.desktop"
        )
        assert icon.children == ["/apps/new.desktop"]
        icon.close()

    def test_drop_event_ignores_existing_app(self, qapp_session, config, fake_dock_bar):
        icon = FolderIcon("Utils", ["/apps/old.desktop"], config)
        icon.setParent(fake_dock_bar)

        mime = QMimeData()
        mime.setData(
            "application/x-linxpad-desktop-path",
            b"/apps/old.desktop",
        )
        event = make_drop_event(mime)
        icon.dropEvent(event)

        fake_dock_bar.add_app_to_folder.assert_not_called()
        assert icon.children == ["/apps/old.desktop"]
        icon.close()

    def test_drop_event_without_dock_bar_no_crash(self, qapp_session, config):
        icon = FolderIcon("Utils", [], config)
        mime = QMimeData()
        mime.setData("application/x-linxpad-desktop-path", b"/apps/x.desktop")
        event = make_drop_event(mime)
        icon.dropEvent(event)  # no dock bar parent -> must not raise
        assert icon.children == []
        icon.close()

    def test_find_dock_bar(self, qapp_session, config, fake_dock_bar):
        child = FolderIcon("Utils", [], config)
        child.setParent(fake_dock_bar)
        assert _find_dock_bar(child) is fake_dock_bar
        child.setParent(None)
        child.close()


# ------------------------------------------------------------------ #
# HomeDirFolderIcon
# ------------------------------------------------------------------ #


class TestHomeDirFolderIcon:
    def test_construction(self, qapp_session, config, fake_scanner):
        icon = HomeDirFolderIcon("/tmp", config)
        assert icon.folder_path == "/tmp"
        assert icon.view_type == "grid"
        assert icon.objectName() == "HomeDirFolderIcon"
        assert icon.width() == config.icon_size
        assert icon.acceptDrops()
        # initial prefetch started a scanner
        assert len(FakeScanner.instances) == 1
        assert FakeScanner.instances[0].folder_path == "/tmp"
        assert not icon._is_open
        icon._refresh_timer.stop()
        icon.close()

    def test_accordion_maps_to_fan_stack(self, qapp_session, config, fake_scanner):
        icon = HomeDirFolderIcon("/tmp", config, view_type="accordion")
        assert icon.view_type == "fan_stack"
        icon._refresh_timer.stop()
        icon.close()

    def test_on_scan_complete_updates_files(self, qapp_session, config, fake_scanner):
        icon = HomeDirFolderIcon("/tmp", config)
        files = [Path("/tmp/a.txt"), Path("/tmp/b.txt")]
        icon._on_scan_complete(files)
        assert icon._files == files
        assert icon._scanner_thread is None
        icon._refresh_timer.stop()
        icon.close()

    def test_scan_complete_from_real_thread(
        self, qapp_session, tmp_path, config, monkeypatch
    ):
        """A real FolderScannerThread updates _files on scan_complete."""
        from PyQt6.QtCore import QEventLoop, QTimer

        from linxdock.folder_scanner_thread import FolderScannerThread

        monkeypatch.setattr(
            "linxdock.folder_icon.FolderScannerThread", FolderScannerThread
        )
        (tmp_path / "recent.txt").write_text("data")

        icon = HomeDirFolderIcon(str(tmp_path), config)

        loop = QEventLoop()
        deadline = time.monotonic() + 5

        def poll():
            if icon._scanner_thread is None or time.monotonic() > deadline:
                loop.quit()
            else:
                QTimer.singleShot(20, poll)

        QTimer.singleShot(20, poll)
        loop.exec()

        assert icon._scanner_thread is None
        assert [p.name for p in icon._files] == ["recent.txt"]
        icon._refresh_timer.stop()
        icon.close()

    def test_show_popup_native(
        self, qapp_session, config, fake_scanner, fake_anim, native_mode, monkeypatch
    ):
        FakePopup.created.clear()
        monkeypatch.setattr("linxdock.folder_icon.HomeFolderPopup", FakePopup)

        icon = HomeDirFolderIcon("/tmp", config, view_type="list")
        icon.show()
        icon.show_popup()

        assert isinstance(icon.popup, FakePopup)
        assert icon.popup.parent is icon
        assert icon.popup.shown
        assert icon._is_open
        assert len(fake_anim.shown) == 1
        icon.close()

    def test_close_popup_reopens_state(
        self, qapp_session, config, fake_scanner, fake_anim, native_mode, monkeypatch
    ):
        monkeypatch.setattr("linxdock.folder_icon.HomeFolderPopup", FakePopup)
        icon = HomeDirFolderIcon("/tmp", config)
        icon.show()
        icon.show_popup()
        assert icon._is_open

        icon.close_popup()
        assert icon.popup is None
        assert not icon._is_open
        icon.close()

    def test_left_click_toggles_popup(self, qapp_session, config, fake_scanner):
        icon = HomeDirFolderIcon("/tmp", config)
        toggled = Mock()
        # patch on the instance so the Qt event handler picks it up
        icon.toggle_popup = toggled
        from PyQt6.QtTest import QTest

        QTest.mouseRelease(icon, Qt.MouseButton.LeftButton)
        toggled.assert_called_once()
        icon._refresh_timer.stop()
        icon.close()

    def test_drop_event_copies_file(
        self, qapp_session, config, fake_scanner, fake_dock_bar, tmp_path
    ):
        src = tmp_path / "downloads" / "hello.txt"
        src.parent.mkdir()
        src.write_text("hi")
        dest = tmp_path / "documents"
        dest.mkdir()

        icon = HomeDirFolderIcon(str(dest), config)
        icon.setParent(fake_dock_bar)

        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(src))])
        event = make_drop_event(mime)
        icon.dropEvent(event)

        assert (dest / "hello.txt").read_text() == "hi"
        # a rescan was triggered after the successful drop
        assert FakeScanner.instances[-1].folder_path == str(dest)
        icon._refresh_timer.stop()
        icon.close()

    def test_drop_event_ignores_non_url_mime(
        self, qapp_session, config, fake_scanner, tmp_path
    ):
        icon = HomeDirFolderIcon(str(tmp_path), config)
        before = len(FakeScanner.instances)
        mime = QMimeData()  # no urls
        event = make_drop_event(mime)
        icon.dropEvent(event)
        assert len(FakeScanner.instances) == before  # no rescan
        icon._refresh_timer.stop()
        icon.close()

    def test_close_stops_running_scanner(self, qapp_session, config, fake_scanner):
        icon = HomeDirFolderIcon("/tmp", config)
        thread = FakeScanner.instances[0]
        thread._running = True
        icon.close()
        assert thread.quit_called
        assert icon._scanner_thread is None

    def test_remove_self_calls_dock_bar(
        self, qapp_session, config, fake_scanner, fake_dock_bar
    ):
        icon = HomeDirFolderIcon("/tmp", config)
        icon.setParent(fake_dock_bar)
        icon._remove_self()
        fake_dock_bar.remove_home_folder.assert_called_once_with("/tmp")
        icon._refresh_timer.stop()
        icon.close()

    def test_set_view_updates_config(
        self, qapp_session, config, fake_scanner, fake_dock_bar, monkeypatch
    ):
        saved = []
        monkeypatch.setattr("linxdock.config.save_config", lambda c: saved.append(c))
        fake_dock_bar.config.home_folder_views = {}

        icon = HomeDirFolderIcon("/tmp", config, view_type="grid")
        icon.setParent(fake_dock_bar)
        icon._set_view("list")

        assert icon.view_type == "list"
        assert fake_dock_bar.config.home_folder_views["/tmp"] == "list"
        assert saved
        icon._refresh_timer.stop()
        icon.close()


# ------------------------------------------------------------------ #
# FolderScannerThread – file scanning
# ------------------------------------------------------------------ #


class TestFolderScannerThread:
    """Direct tests for FolderScannerThread async file scanning."""

    def test_scan_emits_files_from_tmp_dir(self, qapp_session, tmp_path):
        """scan_complete is emitted with the correct file list."""
        from PyQt6.QtCore import QEventLoop, QTimer

        from linxdock.folder_scanner_thread import FolderScannerThread

        # Create some test files with distinct names
        (tmp_path / "alpha.txt").write_text("a")
        (tmp_path / "beta.txt").write_text("b")
        (tmp_path / "gamma.txt").write_text("c")

        received: list = []
        loop = QEventLoop()

        thread = FolderScannerThread(str(tmp_path))
        thread.scan_complete.connect(
            lambda files: (received.extend(files), loop.quit())
        )

        # Safety timeout so the test never hangs
        QTimer.singleShot(5000, loop.quit)
        thread.start()
        loop.exec()
        thread.wait(2000)

        assert len(received) == 3
        names = {p.name for p in received}
        assert names == {"alpha.txt", "beta.txt", "gamma.txt"}

    def test_scan_emits_empty_list_for_empty_dir(self, qapp_session, tmp_path):
        """Empty directory produces an empty list, not an error."""
        from PyQt6.QtCore import QEventLoop, QTimer

        from linxdock.folder_scanner_thread import FolderScannerThread

        received: list = [None]  # sentinel
        loop = QEventLoop()

        thread = FolderScannerThread(str(tmp_path))
        thread.scan_complete.connect(
            lambda files: (received.__setitem__(0, files), loop.quit())
        )

        QTimer.singleShot(5000, loop.quit)
        thread.start()
        loop.exec()
        thread.wait(2000)

        assert received[0] == []

    def test_scan_excludes_hidden_files(self, qapp_session, tmp_path):
        """Files starting with '.' are excluded from results."""
        from PyQt6.QtCore import QEventLoop, QTimer

        from linxdock.folder_scanner_thread import FolderScannerThread

        (tmp_path / "visible.txt").write_text("v")
        (tmp_path / ".hidden").write_text("h")

        received: list = []
        loop = QEventLoop()

        thread = FolderScannerThread(str(tmp_path))
        thread.scan_complete.connect(
            lambda files: (received.extend(files), loop.quit())
        )

        QTimer.singleShot(5000, loop.quit)
        thread.start()
        loop.exec()
        thread.wait(2000)

        assert len(received) == 1
        assert received[0].name == "visible.txt"

    def test_scan_respects_n_limit(self, qapp_session, tmp_path):
        """Only up to *n* files are returned when the directory has more."""
        from PyQt6.QtCore import QEventLoop, QTimer

        from linxdock.folder_scanner_thread import FolderScannerThread

        for i in range(10):
            (tmp_path / f"file_{i:02d}.txt").write_text(str(i))

        received: list = []
        loop = QEventLoop()

        thread = FolderScannerThread(str(tmp_path), n=4)
        thread.scan_complete.connect(
            lambda files: (received.extend(files), loop.quit())
        )

        QTimer.singleShot(5000, loop.quit)
        thread.start()
        loop.exec()
        thread.wait(2000)

        assert len(received) == 4

    def test_scan_nonexistent_dir_emits_empty(self, qapp_session, tmp_path):
        """Scanning a path that doesn't exist emits an empty list safely."""
        from PyQt6.QtCore import QEventLoop, QTimer

        from linxdock.folder_scanner_thread import FolderScannerThread

        received: list = [None]
        loop = QEventLoop()

        thread = FolderScannerThread(str(tmp_path / "does_not_exist"))
        thread.scan_complete.connect(
            lambda files: (received.__setitem__(0, files), loop.quit())
        )

        QTimer.singleShot(5000, loop.quit)
        thread.start()
        loop.exec()
        thread.wait(2000)

        assert received[0] == []


# ------------------------------------------------------------------ #
# Popup positioning
# ------------------------------------------------------------------ #


class TestPopupPositioning:
    """Verify popup placement logic in native (non-layer-shell) mode.

    Covers:
    - FolderIcon: popup appears above the icon (py = icon_y - popup_h - 10)
    - FolderIcon: clamps to below when above-screen placement would go off-screen
    - HomeDirFolderIcon (grid/list): horizontally centred on the icon
    - HomeDirFolderIcon: clamps to below when popup would exceed screen top
    - HomeDirFolderIcon (fan_stack): icon right-edge is aligned to _fan_icon_right_offset
    """

    # ---------------------------------------------------------------- helpers

    @staticmethod
    def _make_screen_rect(x=0, y=0, w=1920, h=1080):
        """Return a mock screen whose .geometry() has the given bounds."""
        from PyQt6.QtCore import QRect

        screen = Mock()
        screen.geometry.return_value = QRect(x, y, w, h)
        return screen

    # ---------------------------------------------------------------- FolderIcon

    def test_folder_icon_popup_above_icon(
        self, qapp_session, config, monkeypatch, fake_anim, native_mode
    ):
        """Popup should be placed *above* the icon when there is room."""
        monkeypatch.setattr("linxdock.folder_icon.parse_desktop_file", lambda p: None)
        monkeypatch.setattr("linxdock.folder_icon.FolderPopup", FakePopup)

        icon = FolderIcon("Utils", [], config)
        icon.show()

        # Simulate icon at (200, 900) on a 1920×1080 screen
        icon_global_x, icon_global_y = 200, 900
        monkeypatch.setattr(
            icon,
            "mapToGlobal",
            lambda pt: type(pt)(pt.x() + icon_global_x, pt.y() + icon_global_y),
        )
        monkeypatch.setattr(
            icon,
            "screen",
            lambda: self._make_screen_rect(0, 0, 1920, 1080),
        )

        icon.show_popup()

        popup = icon.popup
        assert popup is not None
        # Height is 100 (from FakePopup); expect py = 900 - 100 - 10 = 790
        assert popup.move_args is not None
        px, py = popup.move_args
        assert px == icon_global_x
        assert py == icon_global_y - popup.height() - 10
        icon.close()

    def test_folder_icon_popup_clamps_below_when_no_room_above(
        self, qapp_session, config, monkeypatch, fake_anim, native_mode
    ):
        """When placement above would go off-screen, popup should drop below."""
        monkeypatch.setattr("linxdock.folder_icon.parse_desktop_file", lambda p: None)
        monkeypatch.setattr("linxdock.folder_icon.FolderPopup", FakePopup)

        icon = FolderIcon("Utils", [], config)
        icon.show()

        # Icon near the top of the screen — placing above it would give py < 0
        icon_global_x, icon_global_y = 200, 50
        monkeypatch.setattr(
            icon,
            "mapToGlobal",
            lambda pt: type(pt)(pt.x() + icon_global_x, pt.y() + icon_global_y),
        )
        monkeypatch.setattr(
            icon,
            "screen",
            lambda: self._make_screen_rect(0, 0, 1920, 1080),
        )

        icon.show_popup()

        popup = icon.popup
        assert popup is not None
        _px, py = popup.move_args
        # Should fall through to below-icon placement
        assert py == icon_global_y + icon.height() + 10
        icon.close()

    # ---------------------------------------------------------------- HomeDirFolderIcon

    def test_home_folder_popup_centred_on_icon(
        self, qapp_session, config, fake_scanner, fake_anim, native_mode, monkeypatch
    ):
        """Grid/list popup should be centred horizontally over the icon."""
        FakePopup.created.clear()
        monkeypatch.setattr("linxdock.folder_icon.HomeFolderPopup", FakePopup)

        icon = HomeDirFolderIcon("/tmp", config, view_type="grid")
        icon.show()

        icon_global_x, icon_global_y = 400, 900
        monkeypatch.setattr(
            icon,
            "mapToGlobal",
            lambda pt: type(pt)(pt.x() + icon_global_x, pt.y() + icon_global_y),
        )
        monkeypatch.setattr(
            icon,
            "screen",
            lambda: self._make_screen_rect(0, 0, 1920, 1080),
        )

        icon.show_popup()

        popup = icon.popup
        assert popup is not None
        assert popup.move_args is not None
        px, py = popup.move_args
        # Centred: px = icon_x + icon_w//2 - popup_w//2
        expected_px = icon_global_x + icon.width() // 2 - popup.width() // 2
        assert px == expected_px
        # Above: py = icon_y - popup_h - 10
        assert py == icon_global_y - popup.height() - 10
        icon._refresh_timer.stop()
        icon.close()

    def test_home_folder_popup_clamps_below_when_no_room_above(
        self, qapp_session, config, fake_scanner, fake_anim, native_mode, monkeypatch
    ):
        """Popup should shift below the icon when it would exceed the screen top."""
        monkeypatch.setattr("linxdock.folder_icon.HomeFolderPopup", FakePopup)

        icon = HomeDirFolderIcon("/tmp", config, view_type="list")
        icon.show()

        icon_global_x, icon_global_y = 400, 20  # near top → would go off-screen
        monkeypatch.setattr(
            icon,
            "mapToGlobal",
            lambda pt: type(pt)(pt.x() + icon_global_x, pt.y() + icon_global_y),
        )
        monkeypatch.setattr(
            icon,
            "screen",
            lambda: self._make_screen_rect(0, 0, 1920, 1080),
        )

        icon.show_popup()

        popup = icon.popup
        assert popup is not None
        _px, py = popup.move_args
        assert py == icon_global_y + icon.height() + 10
        icon._refresh_timer.stop()
        icon.close()

    def test_home_folder_fan_popup_aligns_to_offset(
        self, qapp_session, config, fake_scanner, fake_anim, native_mode, monkeypatch
    ):
        """Fan-stack popup right edge should align to the icon's right edge."""
        _fan_offset = 20  # simulates content._fan_icon_right_offset

        class FanFakePopup(FakePopup):
            _fan_icon_right_offset = _fan_offset

        monkeypatch.setattr("linxdock.folder_icon.HomeFolderPopup", FanFakePopup)

        icon = HomeDirFolderIcon("/tmp", config, view_type="fan_stack")
        icon.show()

        icon_global_x, icon_global_y = 500, 900
        monkeypatch.setattr(
            icon,
            "mapToGlobal",
            lambda pt: type(pt)(pt.x() + icon_global_x, pt.y() + icon_global_y),
        )
        monkeypatch.setattr(
            icon,
            "screen",
            lambda: self._make_screen_rect(0, 0, 1920, 1080),
        )

        icon.show_popup()

        popup = icon.popup
        assert popup is not None
        px, _py = popup.move_args
        # px = (icon_x + icon_w) - _fan_icon_right_offset
        expected_px = (icon_global_x + icon.width()) - _fan_offset
        assert px == expected_px
        icon._refresh_timer.stop()
        icon.close()
