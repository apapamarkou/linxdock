"""Tests for folder drag-reorder (Req 4.1, 4.2, 4.3)."""

import pytest

from linxdock.config import AppearanceConfig, DockConfig
from linxdock.dock_bar_pinning import DockBarPinning

# ---------------------------------------------------------------------------
# Minimal stub for DockBarPinning (no Qt needed for reorder logic)
# ---------------------------------------------------------------------------


class _StubDockBar(DockBarPinning):
    """Minimal stand-in that satisfies DockBarPinning's attribute requirements."""

    def __init__(self, config: DockConfig):
        self.config = config
        self.pinned_icons: list = []
        self.running_icons: list = []
        self.home_folder_icons: list = []
        self._persist_calls: list = []
        self._rebuild_calls: int = 0

    def _persist(self):
        # Record a snapshot of the config state at time of persist
        self._persist_calls.append(
            {
                "pinned_folders": dict(self.config.pinned_folders),
                "pinned_home_folders": list(self.config.pinned_home_folders),
            }
        )

    def _rebuild(self):
        self._rebuild_calls += 1


@pytest.fixture
def config_with_folders():
    return DockConfig(
        position="bottom",
        icon_size=48,
        appearance=AppearanceConfig(padding=8, icon_spacing=6),
        pinned_apps=[],
        pinned_folders={
            "Work": ["/usr/share/applications/code.desktop"],
            "Media": ["/usr/share/applications/vlc.desktop"],
            "Games": ["/usr/share/applications/steam.desktop"],
        },
    )


@pytest.fixture
def config_with_home_folders():
    return DockConfig(
        position="bottom",
        icon_size=48,
        appearance=AppearanceConfig(padding=8, icon_spacing=6),
        pinned_apps=[],
        pinned_home_folders=[
            "/home/user/Downloads",
            "/home/user/Documents",
            "/home/user/Music",
        ],
    )


# ---------------------------------------------------------------------------
# reorder_folder (named folders)
# ---------------------------------------------------------------------------


def test_reorder_named_folder_inside_zone_persists(config_with_folders):
    """Dropping a named folder at a new index inside the zone reorders and persists."""
    bar = _StubDockBar(config_with_folders)

    # Move "Games" (index 2) to index 0
    bar.reorder_folder("Games", 0)

    keys = list(bar.config.pinned_folders.keys())
    assert keys == ["Games", "Work", "Media"]
    assert bar._persist_calls, "persist should have been called"
    assert bar._rebuild_calls == 1


def test_reorder_named_folder_to_same_index_is_noop(config_with_folders):
    """Moving a folder to its current index is a no-op."""
    bar = _StubDockBar(config_with_folders)
    original = list(bar.config.pinned_folders.keys())

    bar.reorder_folder("Media", 1)

    assert list(bar.config.pinned_folders.keys()) == original
    assert not bar._persist_calls


def test_reorder_named_folder_outside_zone_leaves_order_unchanged(config_with_folders):
    """index == -1 (outside Folder_Zone) must not change order."""
    bar = _StubDockBar(config_with_folders)
    original = list(bar.config.pinned_folders.keys())

    bar.reorder_folder("Work", -1)

    assert list(bar.config.pinned_folders.keys()) == original
    assert not bar._persist_calls


def test_reorder_named_folder_unknown_name_is_noop(config_with_folders):
    """Non-existent folder name is silently ignored."""
    bar = _StubDockBar(config_with_folders)
    original = list(bar.config.pinned_folders.keys())

    bar.reorder_folder("DoesNotExist", 0)

    assert list(bar.config.pinned_folders.keys()) == original
    assert not bar._persist_calls


def test_reorder_named_folder_clamps_to_last(config_with_folders):
    """An index beyond the list end is clamped to the last position."""
    bar = _StubDockBar(config_with_folders)

    bar.reorder_folder("Work", 999)

    keys = list(bar.config.pinned_folders.keys())
    assert keys[-1] == "Work"
    assert bar._persist_calls


# ---------------------------------------------------------------------------
# reorder_home_folder (home-directory folders)
# ---------------------------------------------------------------------------


def test_reorder_home_folder_inside_zone_persists(config_with_home_folders):
    """Dropping a home folder at a new index inside the zone reorders and persists."""
    bar = _StubDockBar(config_with_home_folders)

    # Move "Music" (index 2) to index 0
    bar.reorder_home_folder("/home/user/Music", 0)

    assert bar.config.pinned_home_folders == [
        "/home/user/Music",
        "/home/user/Downloads",
        "/home/user/Documents",
    ]
    assert bar._persist_calls
    assert bar._rebuild_calls == 1


def test_reorder_home_folder_outside_zone_leaves_order_unchanged(
    config_with_home_folders,
):
    """index == -1 (outside Folder_Zone) must not change order."""
    bar = _StubDockBar(config_with_home_folders)
    original = list(bar.config.pinned_home_folders)

    bar.reorder_home_folder("/home/user/Downloads", -1)

    assert bar.config.pinned_home_folders == original
    assert not bar._persist_calls


def test_reorder_home_folder_unknown_path_is_noop(config_with_home_folders):
    """Non-existent path is silently ignored."""
    bar = _StubDockBar(config_with_home_folders)
    original = list(bar.config.pinned_home_folders)

    bar.reorder_home_folder("/nonexistent/path", 0)

    assert bar.config.pinned_home_folders == original
    assert not bar._persist_calls


def test_reorder_home_folder_to_same_index_is_noop(config_with_home_folders):
    """Moving a home folder to its current position is a no-op."""
    bar = _StubDockBar(config_with_home_folders)
    original = list(bar.config.pinned_home_folders)

    bar.reorder_home_folder("/home/user/Downloads", 0)

    assert bar.config.pinned_home_folders == original
    assert not bar._persist_calls


def test_reorder_home_folder_clamps_to_last(config_with_home_folders):
    """An index beyond the list end is clamped to the last position."""
    bar = _StubDockBar(config_with_home_folders)

    bar.reorder_home_folder("/home/user/Downloads", 999)

    assert bar.config.pinned_home_folders[-1] == "/home/user/Downloads"
    assert bar._persist_calls
