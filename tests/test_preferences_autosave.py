"""Tests for preferences auto-save and new confirmation toggles (Requirements 13.1–13.7)."""

import pytest
from PyQt6.QtWidgets import QDialogButtonBox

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
# 3. Confirm-trash-drop checkbox removed (Req 7.2)
# ---------------------------------------------------------------------------


def test_confirm_trash_drop_checkbox_removed(dialog):
    assert not hasattr(dialog, "confirm_trash_drop_checkbox")
    assert not hasattr(dialog.get_config(), "confirm_trash_drop")
