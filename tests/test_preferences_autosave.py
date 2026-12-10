"""Tests for preferences auto-save and new confirmation toggles (Requirements 13.1–13.7)."""

from unittest.mock import patch

import pytest
from PyQt6.QtWidgets import QCheckBox, QDialogButtonBox

from linxdock.config import DockConfig
from linxdock.preferences import PreferencesDialog


@pytest.fixture
def default_config():
    return DockConfig()


@pytest.fixture
def dialog(qapp_session, default_config):
    dlg = PreferencesDialog(default_config)
    yield dlg
    dlg.close()
    qapp_session.processEvents()


# ---------------------------------------------------------------------------
# 1. No OK / Apply / Cancel buttons
# ---------------------------------------------------------------------------


def test_no_dialog_button_box(dialog):
    """PreferencesDialog must not contain a QDialogButtonBox (Req 13.1)."""
    button_boxes = dialog.findChildren(QDialogButtonBox)
    assert len(button_boxes) == 0, "Found unexpected QDialogButtonBox in preferences"


def test_no_ok_button(dialog):
    """There must be no button labelled 'OK' (Req 13.1)."""
    from PyQt6.QtWidgets import QPushButton

    labels = [b.text().strip().lower() for b in dialog.findChildren(QPushButton)]
    assert "ok" not in labels


def test_no_apply_button(dialog):
    """There must be no button labelled 'Apply' (Req 13.1)."""
    from PyQt6.QtWidgets import QPushButton

    labels = [b.text().strip().lower() for b in dialog.findChildren(QPushButton)]
    assert "apply" not in labels


def test_no_cancel_button(dialog):
    """There must be no button labelled 'Cancel' (Req 13.1)."""
    from PyQt6.QtWidgets import QPushButton

    labels = [b.text().strip().lower() for b in dialog.findChildren(QPushButton)]
    assert "cancel" not in labels


# ---------------------------------------------------------------------------
# 2. Save is triggered within ~200 ms after a widget change
# ---------------------------------------------------------------------------


def test_widget_change_triggers_save_within_200ms(qapp_session, default_config):
    """Changing a widget must call save_config within 200 ms (Req 13.2)."""
    saved = []

    with patch(
        "linxdock.preferences.save_config", side_effect=lambda cfg: saved.append(cfg)
    ):
        dlg = PreferencesDialog(default_config)
        # Change icon size spinbox by one step
        dlg.icon_size_spinbox.setValue(dlg.icon_size_spinbox.value() + 1)

        # Process events for up to 200 ms
        from PyQt6.QtCore import QEventLoop, QTimer

        loop = QEventLoop()
        QTimer.singleShot(200, loop.quit)
        loop.exec()

        dlg.close()
        qapp_session.processEvents()

    assert len(saved) >= 1, "save_config was not called within 200 ms of widget change"


def test_debounce_coalesces_rapid_changes(qapp_session, default_config):
    """Rapid widget changes should result in a single save (debounce, Req 13.2)."""
    saved = []

    with patch(
        "linxdock.preferences.save_config", side_effect=lambda cfg: saved.append(cfg)
    ):
        dlg = PreferencesDialog(default_config)
        base = dlg.icon_size_spinbox.value()
        for v in range(base + 1, base + 6):
            dlg.icon_size_spinbox.setValue(v)

        from PyQt6.QtCore import QEventLoop, QTimer

        loop = QEventLoop()
        QTimer.singleShot(300, loop.quit)
        loop.exec()

        dlg.close()
        qapp_session.processEvents()

    # Should be exactly 1 (or at most 2 if a timer fired mid-sequence)
    assert 1 <= len(saved) <= 2, f"Expected debounced to 1-2 saves, got {len(saved)}"


# ---------------------------------------------------------------------------
# 3. Confirm-trash-drop and confirm-folder-drop checkboxes
# ---------------------------------------------------------------------------


def test_confirm_trash_drop_checkbox_exists(dialog):
    """Behavior tab must contain a 'confirm_trash_drop' checkbox (Req 13.6)."""
    assert hasattr(dialog, "confirm_trash_drop_checkbox")
    assert isinstance(dialog.confirm_trash_drop_checkbox, QCheckBox)


def test_confirm_folder_drop_checkbox_exists(dialog):
    """Behavior tab must contain a 'confirm_folder_drop' checkbox (Req 13.7)."""
    assert hasattr(dialog, "confirm_folder_drop_checkbox")
    assert isinstance(dialog.confirm_folder_drop_checkbox, QCheckBox)


def test_confirm_trash_drop_reflects_config_true(qapp_session):
    """confirm_trash_drop checkbox must be checked when config value is True."""
    cfg = DockConfig(confirm_trash_drop=True)
    dlg = PreferencesDialog(cfg)
    assert dlg.confirm_trash_drop_checkbox.isChecked()
    dlg.close()
    qapp_session.processEvents()


def test_confirm_trash_drop_reflects_config_false(qapp_session):
    """confirm_trash_drop checkbox must be unchecked when config value is False."""
    cfg = DockConfig(confirm_trash_drop=False)
    dlg = PreferencesDialog(cfg)
    assert not dlg.confirm_trash_drop_checkbox.isChecked()
    dlg.close()
    qapp_session.processEvents()


def test_confirm_folder_drop_reflects_config_true(qapp_session):
    """confirm_folder_drop checkbox must be checked when config value is True."""
    cfg = DockConfig(confirm_folder_drop=True)
    dlg = PreferencesDialog(cfg)
    assert dlg.confirm_folder_drop_checkbox.isChecked()
    dlg.close()
    qapp_session.processEvents()


def test_confirm_folder_drop_reflects_config_false(qapp_session):
    """confirm_folder_drop checkbox must be unchecked when config value is False."""
    cfg = DockConfig(confirm_folder_drop=False)
    dlg = PreferencesDialog(cfg)
    assert not dlg.confirm_folder_drop_checkbox.isChecked()
    dlg.close()
    qapp_session.processEvents()


def test_confirm_trash_drop_saved_in_get_config(dialog):
    """get_config() must include confirm_trash_drop from the checkbox state."""
    dialog.confirm_trash_drop_checkbox.setChecked(False)
    cfg = dialog.get_config()
    assert cfg.confirm_trash_drop is False

    dialog.confirm_trash_drop_checkbox.setChecked(True)
    cfg = dialog.get_config()
    assert cfg.confirm_trash_drop is True


def test_confirm_folder_drop_saved_in_get_config(dialog):
    """get_config() must include confirm_folder_drop from the checkbox state."""
    dialog.confirm_folder_drop_checkbox.setChecked(False)
    cfg = dialog.get_config()
    assert cfg.confirm_folder_drop is False

    dialog.confirm_folder_drop_checkbox.setChecked(True)
    cfg = dialog.get_config()
    assert cfg.confirm_folder_drop is True
