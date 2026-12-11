"""Mocked backend tests for window_control.raise_window_for_folder.

Covers:
- window found and raised (backend returns True)
- window found but minimized (restore + raise, backend returns True)
- no window found (backend returns False → caller should fall back)
- backend raises AttributeError (falls back gracefully, returns False)
- no backend, no Xlib (returns False without crashing)
"""

import sys
from types import SimpleNamespace
import pytest
from unittest.mock import MagicMock, patch


import linxdock.window_control as wc

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _default_fm():
    with patch.object(
        wc, "default_file_manager_desktop_id", return_value="org.kde.dolphin"
    ):
        yield


def _make_backend(raise_result=True):
    """Return a mock backend where raise_window_for_folder returns raise_result."""
    backend = MagicMock()
    backend.raise_window_for_folder.return_value = raise_result
    return backend


# ---------------------------------------------------------------------------
# Backend (Wayland) path
# ---------------------------------------------------------------------------


def test_raise_found_calls_backend_with_folder_name(tmp_path):
    """When a window exists, the backend is called with just the folder name."""
    folder = tmp_path / "Documents"
    folder.mkdir()

    backend = _make_backend(raise_result=True)
    with patch.object(wc, "window_backend", backend):
        result = wc.raise_window_for_folder(folder)

    assert result is True
    backend.raise_window_for_folder.assert_called_once_with(
        "Documents", "org.kde.dolphin"
    )


def test_raise_no_window_returns_false(tmp_path):
    """When no matching window exists, the backend returns False."""
    folder = tmp_path / "Pictures"
    folder.mkdir()

    backend = _make_backend(raise_result=False)
    with patch.object(wc, "window_backend", backend):
        result = wc.raise_window_for_folder(folder)

    assert result is False


def test_raise_minimized_window_restored(tmp_path):
    """Backend is responsible for unminimizing; we just check return value propagates."""
    folder = tmp_path / "Downloads"
    folder.mkdir()

    # Simulate backend that handles both restore and raise, returns True
    backend = _make_backend(raise_result=True)
    with patch.object(wc, "window_backend", backend):
        result = wc.raise_window_for_folder(folder)

    assert result is True
    backend.raise_window_for_folder.assert_called_once_with(
        "Downloads", "org.kde.dolphin"
    )


def test_backend_attribute_error_returns_false(tmp_path):
    """If the backend lacks raise_window_for_folder, return False gracefully."""
    folder = tmp_path / "Music"
    folder.mkdir()

    backend = MagicMock(spec=[])  # no attributes
    with patch.object(wc, "window_backend", backend):
        result = wc.raise_window_for_folder(folder)

    assert result is False


def test_backend_runtime_error_returns_false(tmp_path):
    """If the backend raises RuntimeError, return False gracefully."""
    folder = tmp_path / "Videos"
    folder.mkdir()

    backend = MagicMock()
    backend.raise_window_for_folder.side_effect = RuntimeError("D-Bus gone")
    with patch.object(wc, "window_backend", backend):
        result = wc.raise_window_for_folder(folder)

    assert result is False


# ---------------------------------------------------------------------------
# No backend, no Xlib
# ---------------------------------------------------------------------------


def test_no_backend_no_xlib_returns_false(tmp_path):
    """Without a backend or Xlib, raise_window_for_folder must return False."""
    folder = tmp_path / "Projects"
    folder.mkdir()

    with patch.object(wc, "window_backend", None), patch.object(wc, "HAS_XLIB", False):
        result = wc.raise_window_for_folder(folder)

    assert result is False


# ---------------------------------------------------------------------------
# X11 path (mocked Xlib)
# ---------------------------------------------------------------------------


def _make_xlib_window(wid, title, hidden=False, NET_WM_STATE_HIDDEN_atom=99):
    """Return a mock X11 window object."""
    win = MagicMock()

    def get_full_property(atom, _type):
        # _NET_WM_NAME atom = 10, WM_NAME = 11 (arbitrary in this mock)
        if atom == 10:
            prop = SimpleNamespace(value=title.encode("utf-8"))
            return prop
        if atom == 11:
            return None
        if atom == 102:  # WM_CLASS
            return SimpleNamespace(value=b"dolphin\x00dolphin\x00")
        if atom == 98:  # _NET_WM_STATE
            if hidden:
                return SimpleNamespace(value=[NET_WM_STATE_HIDDEN_atom])
            return SimpleNamespace(value=[])
        return None

    win.get_full_property.side_effect = get_full_property
    return win


def _build_xlib_mock(windows_dict, folder_name_to_match):
    """
    Build a fake Xlib.display.Display() mock.

    windows_dict: {wid: (title, is_hidden)}
    """
    xlib_mod = MagicMock()

    display = MagicMock()

    screen = MagicMock()
    root = MagicMock()

    # Atom table
    atoms = {
        "_NET_CLIENT_LIST": 1,
        "_NET_WM_NAME": 10,
        "WM_NAME": 11,
        "_NET_WM_STATE": 98,
        "_NET_WM_STATE_HIDDEN": 99,
        "_NET_ACTIVE_WINDOW": 100,
        "WM_CHANGE_STATE": 101,
        "WM_CLASS": 102,
    }

    display.intern_atom.side_effect = lambda name: atoms.get(name, 0)
    display.screen.return_value = screen
    screen.root = root

    # _NET_CLIENT_LIST
    wids = list(windows_dict.keys())
    root.get_full_property.return_value = SimpleNamespace(value=wids)

    NET_WM_STATE_HIDDEN_atom = 99

    def create_resource(kind, wid):
        if kind == "window":
            title, hidden = windows_dict.get(wid, ("", False))
            return _make_xlib_window(wid, title, hidden, NET_WM_STATE_HIDDEN_atom)
        raise ValueError(f"Unknown kind {kind}")

    display.create_resource_object.side_effect = create_resource
    xlib_mod.display.Display.return_value = display
    xlib_mod.X.AnyPropertyType = 0
    xlib_mod.X.CurrentTime = 0
    xlib_mod.X.SubstructureRedirectMask = 1
    xlib_mod.X.SubstructureNotifyMask = 2

    # ClientMessage event
    event_instance = MagicMock()
    xlib_mod.protocol.event.ClientMessage.return_value = event_instance

    return xlib_mod, display, root


def test_x11_found_raises_window(tmp_path):
    """X11 path: a window whose title contains the folder name is activated."""
    folder = tmp_path / "Projects"
    folder.mkdir()

    windows = {1001: ("Projects - Dolphin", False)}
    xlib_mock, display, root = _build_xlib_mock(windows, "Projects")

    with (
        patch.object(wc, "window_backend", None),
        patch.object(wc, "HAS_XLIB", True),
        patch.dict(
            sys.modules,
            {
                "Xlib": xlib_mock,
                "Xlib.display": xlib_mock.display,
                "Xlib.protocol": xlib_mock.protocol,
                "Xlib.protocol.event": xlib_mock.protocol.event,
                "Xlib.X": xlib_mock.X,
            },
        ),
        patch.object(wc, "Xlib", xlib_mock),
    ):
        result = wc.raise_window_for_folder(folder)

    assert result is True
    display.flush.assert_called_once()
    display.close.assert_called()


def test_x11_no_match_returns_false(tmp_path):
    """X11 path: no window matches → returns False."""
    folder = tmp_path / "Secrets"
    folder.mkdir()

    windows = {1002: ("Downloads - Thunar", False)}
    xlib_mock, display, root = _build_xlib_mock(windows, "Secrets")

    with (
        patch.object(wc, "window_backend", None),
        patch.object(wc, "HAS_XLIB", True),
        patch.object(wc, "Xlib", xlib_mock),
    ):
        result = wc.raise_window_for_folder(folder)

    assert result is False
    display.flush.assert_not_called()


def test_x11_minimized_window_sends_unminimize(tmp_path):
    """X11 path: a hidden window triggers a _NET_WM_STATE remove event."""
    folder = tmp_path / "Archive"
    folder.mkdir()

    windows = {2001: ("Archive - Nautilus", True)}  # hidden=True
    xlib_mock, display, root = _build_xlib_mock(windows, "Archive")

    with (
        patch.object(wc, "window_backend", None),
        patch.object(wc, "HAS_XLIB", True),
        patch.object(wc, "Xlib", xlib_mock),
    ):
        result = wc.raise_window_for_folder(folder)

    assert result is True
    # Two send_event calls: one for unminimize, one for activate
    assert root.send_event.call_count == 2


def test_no_default_file_manager_returns_false(tmp_path):
    backend = _make_backend(raise_result=True)
    with (
        patch.object(wc, "default_file_manager_desktop_id", return_value=""),
        patch.object(wc, "window_backend", backend),
    ):
        assert wc.raise_window_for_folder(tmp_path) is False
    backend.raise_window_for_folder.assert_not_called()


def test_x11_class_mismatch_not_raised(tmp_path):
    windows = {1001: ("Projects - Firefox", False)}
    xlib_mock, display, root = _build_xlib_mock(windows, "Projects")
    with (
        patch.object(
            wc, "default_file_manager_desktop_id", return_value="org.gnome.Nautilus"
        ),
        patch.object(wc, "window_backend", None),
        patch.object(wc, "HAS_XLIB", True),
        patch.object(wc, "Xlib", xlib_mock),
    ):
        assert wc.raise_window_for_folder(tmp_path / "Projects") is False


# ---------------------------------------------------------------------------
# folder_popup._open_path fallback to file_manager.open_uri
# ---------------------------------------------------------------------------


def test_open_path_falls_back_to_open_uri_when_no_match(tmp_path):
    from linxdock import file_manager
    from linxdock.folder_popup import _open_path

    with (
        patch.object(wc, "raise_window_for_folder", return_value=False),
        patch.object(file_manager, "open_uri", return_value=True) as open_uri,
    ):
        _open_path(str(tmp_path))
    open_uri.assert_called_once_with(tmp_path.resolve().as_uri())


def test_open_path_falls_back_to_open_uri_when_raise_raises(tmp_path):
    from linxdock import file_manager
    from linxdock.folder_popup import _open_path

    with (
        patch.object(wc, "raise_window_for_folder", side_effect=RuntimeError("boom")),
        patch.object(file_manager, "open_uri", return_value=True) as open_uri,
    ):
        _open_path(str(tmp_path))
    open_uri.assert_called_once_with(tmp_path.resolve().as_uri())


def test_open_path_skips_open_uri_when_raised(tmp_path):
    from linxdock import file_manager
    from linxdock.folder_popup import _open_path

    with (
        patch.object(wc, "raise_window_for_folder", return_value=True),
        patch.object(file_manager, "open_uri") as open_uri,
    ):
        _open_path(str(tmp_path))
    open_uri.assert_not_called()


def test_open_path_launches_when_no_window_found(tmp_path, monkeypatch):
    """folder_popup._open_path opens the folder once the backend reports no match."""
    from linxdock import file_manager, folder_popup
    from linxdock import window_control as wc_mod

    calls = {}

    def fake_raise(path, on_not_found=None):
        calls["cb"] = on_not_found
        return True

    monkeypatch.setattr(wc_mod, "raise_window_for_folder", fake_raise)
    open_uri = MagicMock(return_value=True)
    monkeypatch.setattr(file_manager, "open_uri", open_uri)
    folder_popup._open_path(str(tmp_path))
    open_uri.assert_not_called()
    calls["cb"]()
    open_uri.assert_called_once_with(tmp_path.resolve().as_uri())
