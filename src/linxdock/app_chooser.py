"""Dialogs for choosing applications and folders (pin targets)."""

import logging
import os
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from .desktop_entry import find_desktop_files, parse_desktop_file
from .icon_theme import get_icon

logger = logging.getLogger(__name__)


def _xdg_dirs() -> list[tuple[str, str]]:
    """Return (label, path) pairs for the standard XDG user directories."""
    home = Path.home()

    def _xdg(key: str, fallback: str) -> Path:
        # Read from xdg-user-dirs config if present
        dirs_file = (
            Path(os.environ.get("XDG_CONFIG_HOME", home / ".config")) / "user-dirs.dirs"
        )
        try:
            if dirs_file.exists():
                for line in dirs_file.read_text().splitlines():
                    line = line.strip()
                    if line.startswith(f"{key}="):
                        val = line.split("=", 1)[1].strip().strip('"')
                        val = val.replace("$HOME", str(home))
                        return Path(val)
        except (FileNotFoundError, ValueError, IndexError):
            pass
        return home / fallback

    candidates = [
        ("Home", home),
        ("Desktop", _xdg("XDG_DESKTOP_DIR", "Desktop")),
        ("Documents", _xdg("XDG_DOCUMENTS_DIR", "Documents")),
        ("Downloads", _xdg("XDG_DOWNLOAD_DIR", "Downloads")),
        ("Music", _xdg("XDG_MUSIC_DIR", "Music")),
        ("Pictures", _xdg("XDG_PICTURES_DIR", "Pictures")),
        ("Videos", _xdg("XDG_VIDEOS_DIR", "Videos")),
        ("Templates", _xdg("XDG_TEMPLATES_DIR", "Templates")),
        ("Public", _xdg("XDG_PUBLICSHARE_DIR", "Public")),
    ]
    seen: set[str] = set()
    result = []
    for label, path in candidates:
        p = str(path)
        if p in seen:
            continue
        seen.add(p)
        result.append((label, p))
    return result


class AppChooserDialog(QDialog):
    """List all installed applications; the user picks one to pin.

    Args:
        exclude: set of .desktop paths already shown (hidden from the list)
    """

    def __init__(self, parent=None, exclude: set[str] | None = None):
        super().__init__(parent)
        self.setWindowTitle("Add Application")
        self.setMinimumSize(420, 480)
        self.selected_desktop_path: str | None = None
        self._all_items: list[QListWidgetItem] = []

        layout = QVBoxLayout(self)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search applications…")
        self.search_edit.textChanged.connect(self._filter)
        layout.addWidget(self.search_edit)

        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self._pick)
        layout.addWidget(self.list_widget)

        self.info_label = QLabel("Double-click or select and press OK.")
        self.info_label.setStyleSheet("color: rgba(255,255,255,140);")
        layout.addWidget(self.info_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._pick_selected)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._populate(exclude or set())

    def _populate(self, exclude: set[str]):
        from PyQt6.QtCore import QCoreApplication

        if QCoreApplication.instance() is not None:
            self.setStyleSheet(
                "QDialog { background-color: rgba(30,30,46,245); color: white; }"
                " QLabel { color: rgba(255,255,255,180); }"
            )

        seen: set[str] = set()
        for path in find_desktop_files():
            if path in exclude or path in seen:
                continue
            entry = parse_desktop_file(path)
            if not entry or not entry.exec_cmd:
                continue
            seen.add(path)

            icon = get_icon(entry.icon_name, 32)
            item = QListWidgetItem(icon, entry.name)
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setToolTip(entry.desktop_path)
            self.list_widget.addItem(item)
            self._all_items.append(item)

        logger.info(f"AppChooserDialog: {self.list_widget.count()} applications listed")

    def _filter(self, text: str):
        text = text.lower()
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            item.setHidden(text not in item.text().lower())

    def _pick_selected(self):
        item = self.list_widget.currentItem()
        if item is None:
            self.info_label.setText("Select an application first.")
            return
        self.selected_desktop_path = item.data(Qt.ItemDataRole.UserRole)
        self.accept()

    def _pick(self, item):
        self.list_widget.setCurrentItem(item)
        self._pick_selected()


def choose_application(parent=None, exclude: set[str] | None = None) -> str | None:
    """Show the app chooser; return the chosen .desktop path or None."""
    dlg = AppChooserDialog(parent, exclude)
    if dlg.exec() == QDialog.DialogCode.Accepted:
        return dlg.selected_desktop_path
    return None


def ask_folder_name(parent=None, existing: list[str] | None = None) -> str | None:
    """Ask for a new folder name, resolving conflicts with a numeric suffix."""
    existing = existing or []
    text, ok = QInputDialog.getText(
        parent, "Add Folder", "Folder name:", text="New Folder"
    )
    if not ok or not text.strip():
        return None
    name = text.strip()
    if name in existing:
        n = 2
        while f"{name} {n}" in existing:
            n += 1
        name = f"{name} {n}"
    return name


def ask_app_for_folder(parent=None, exclude: set[str] | None = None) -> str | None:
    """Convenience wrapper: choose an application to add into a folder."""
    return choose_application(parent, exclude)


class HomeFolderDialog(QDialog):
    """Dialog to pick a home-directory folder to add to the dock.

    Shows XDG dirs in a drop-down and a Browse button to choose a custom path.
    """

    def __init__(self, parent=None, existing: list[str] | None = None):
        super().__init__(parent)
        self.setWindowTitle("Add Folder")
        self.setMinimumWidth(400)
        self.selected_path: str | None = None
        existing = existing or []

        self.setStyleSheet(
            "QDialog { background-color: rgba(30,30,46,245); color: white; }"
            " QLabel { color: rgba(255,255,255,180); }"
            " QComboBox { background: rgba(255,255,255,15); color: white;"
            "   border: 1px solid rgba(255,255,255,40); border-radius: 4px; padding: 4px; }"
            " QComboBox QAbstractItemView { background: rgba(30,30,46,245); color: white; }"
            " QLineEdit { background: rgba(255,255,255,15); color: white;"
            "   border: 1px solid rgba(255,255,255,40); border-radius: 4px; padding: 4px; }"
            " QPushButton { background: rgba(255,255,255,15); color: white;"
            "   border: 1px solid rgba(255,255,255,40); border-radius: 4px; padding: 6px 14px; }"
            " QPushButton:hover { background: rgba(255,255,255,30); }"
            " QPushButton:default { background: rgba(137,180,250,80); }"
        )

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        layout.addWidget(QLabel("Choose a folder to add to the dock:"))

        self._xdg = _xdg_dirs()
        # Remove already-pinned dirs from the list
        existing_set = set(existing)
        available = [(lbl, path) for lbl, path in self._xdg if path not in existing_set]

        self._combo = QComboBox()
        for lbl, path in available:
            self._combo.addItem(lbl, path)
        if not available:
            self._combo.addItem("(all standard folders already added)", "")
            self._combo.setEnabled(False)
        layout.addWidget(self._combo)

        # Custom path row
        custom_row = QHBoxLayout()
        self._custom_edit = QLineEdit()
        self._custom_edit.setPlaceholderText("Or enter / browse a custom path…")
        self._custom_edit.textChanged.connect(self._on_custom_changed)
        browse_btn = QPushButton("Browse…")
        browse_btn.clicked.connect(self._browse)
        custom_row.addWidget(self._custom_edit)
        custom_row.addWidget(browse_btn)
        layout.addLayout(custom_row)

        self._warn = QLabel("")
        self._warn.setStyleSheet("color: rgba(255,120,120,200);")
        layout.addWidget(self._warn)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _on_custom_changed(self, text: str):
        self._warn.setText("")
        if text.strip():
            self._combo.setEnabled(False)
        else:
            self._combo.setEnabled(True)

    def _browse(self):
        path = QFileDialog.getExistingDirectory(
            self,
            "Choose Folder",
            str(Path.home()),
            QFileDialog.Option.ShowDirsOnly,
        )
        if path:
            self._custom_edit.setText(path)

    def _accept(self):
        custom = self._custom_edit.text().strip()
        if custom:
            p = Path(custom)
            if not p.exists() or not p.is_dir():
                self._warn.setText("Path does not exist or is not a folder.")
                return
            self.selected_path = str(p)
        else:
            path = self._combo.currentData()
            if not path:
                self._warn.setText("Select a folder.")
                return
            self.selected_path = path
        self.accept()


def ask_home_folder(parent=None, existing: list[str] | None = None) -> str | None:
    """Show the home-folder picker; return the chosen directory path or None."""
    dlg = HomeFolderDialog(parent, existing)
    if dlg.exec() == QDialog.DialogCode.Accepted:
        return dlg.selected_path
    return None
