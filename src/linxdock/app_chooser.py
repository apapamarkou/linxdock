"""Dialogs for choosing applications and folders (pin targets)."""

import logging

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

from .desktop_entry import find_desktop_files, parse_desktop_file
from .icon_theme import get_icon

logger = logging.getLogger(__name__)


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
