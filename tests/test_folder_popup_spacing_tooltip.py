"""Tests for task 5.2: grid spacing increase and full-name tooltips on folder popup entries.

Validates: Requirements 7.1, 7.2
"""

import pytest

from linxdock.config import DockConfig
from linxdock.folder_popup import (
    HomeFolderPopup,
    FolderPopup,
    _FileTile,
)

# Old spacing values (before task 5.2)
_OLD_FOLDER_POPUP_SPACING = 16
_OLD_GRID_POPUP_SPACING = 10


@pytest.fixture()
def config():
    return DockConfig()


class _FakeParentIcon:
    """Minimal stand-in for HomeDirFolderIcon used by HomeFolderPopup."""

    def __init__(self, folder_path: str):
        self.folder_path = folder_path

    def close_popup(self):
        pass


# ---------------------------------------------------------------------------
# Tooltip tests
# ---------------------------------------------------------------------------


def test_file_tile_tooltip_is_full_path(tmp_path):
    """_FileTile must expose the full filesystem path as its tooltip."""
    f = tmp_path / "my document.pdf"
    f.touch()
    tile = _FileTile(f, tile_size=48)
    assert tile.toolTip() == str(f)


def test_home_folder_grid_tooltip_is_full_path(qtbot, tmp_path, config):
    """Each grid tile in HomeFolderPopup must have its full path as the tooltip."""
    files = []
    for name in ["alpha.txt", "beta.png", "gamma.pdf"]:
        p = tmp_path / name
        p.touch()
        files.append(p)

    parent_icon = _FakeParentIcon(str(tmp_path))
    popup = HomeFolderPopup(parent_icon, files, config, view_type="grid")
    qtbot.addWidget(popup)

    # Gather all _FileTile children and verify their tooltips
    tiles = popup.findChildren(_FileTile)
    assert len(tiles) == len(files), "Expected one _FileTile per file"
    tile_tips = {t.toolTip() for t in tiles}
    expected = {str(f) for f in files}
    assert tile_tips == expected


# ---------------------------------------------------------------------------
# Spacing tests
# ---------------------------------------------------------------------------


def test_folder_popup_spacing_increased(qtbot, config):
    """FolderPopup grid spacing must be larger than the old value of 16."""
    from PyQt6.QtWidgets import QGridLayout

    # Minimal fake app entry
    class _FakeApp:
        name = "TestApp"
        icon_name = "application-x-executable"
        exec_cmd = ""
        desktop_path = "/tmp/fake.desktop"

    popup = FolderPopup(parent=None, apps=[_FakeApp()], config=config)
    qtbot.addWidget(popup)

    grid_layout = popup.findChild(QGridLayout)
    assert grid_layout is not None, "FolderPopup must contain a QGridLayout"
    assert (
        grid_layout.spacing() > _OLD_FOLDER_POPUP_SPACING
    ), f"FolderPopup spacing {grid_layout.spacing()} must exceed old value {_OLD_FOLDER_POPUP_SPACING}"


def test_home_folder_grid_spacing_increased(qtbot, tmp_path, config):
    """HomeFolderPopup grid spacing must be larger than the old value of 10."""
    from PyQt6.QtWidgets import QGridLayout

    f = tmp_path / "file.txt"
    f.touch()
    parent_icon = _FakeParentIcon(str(tmp_path))
    popup = HomeFolderPopup(parent_icon, [f], config, view_type="grid")
    qtbot.addWidget(popup)

    grid_layout = popup.findChild(QGridLayout)
    assert grid_layout is not None, "HomeFolderPopup grid must contain a QGridLayout"
    assert (
        grid_layout.spacing() > _OLD_GRID_POPUP_SPACING
    ), f"HomeFolderPopup grid spacing {grid_layout.spacing()} must exceed old value {_OLD_GRID_POPUP_SPACING}"
