"""Shared pytest fixtures and hooks for linxdock tests."""

import pytest
from PyQt6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def qapp_session():
    """Single QApplication for the entire test session."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def destroy_widget(widget):
    """Safely destroy a parentless QWidget in a test context.

    deleteLater() defers C++ destruction to the next event-loop tick, but
    the Python reference can drop before that tick runs, causing sip to
    call the C++ destructor a second time — triggering Qt's fatal abort.

    The safe sequence is: close the widget so Qt cleans up its children,
    process pending events so deleteLater() callbacks fire while we still
    hold a reference, then explicitly delete the Python object.
    """
    widget.close()
    app = QApplication.instance()
    if app:
        app.processEvents()


@pytest.fixture(autouse=True)
def flush_qt_events(qapp_session):
    """Process pending Qt events after every test so deleteLater() fires
    while QApplication is still alive."""
    yield
    qapp_session.processEvents()


@pytest.fixture(autouse=True)
def _no_host_dolphin(monkeypatch):
    """Keep the host's default file manager out of file_manager tests."""
    from linxdock import file_manager

    monkeypatch.setattr(file_manager, "_default_fm_id", lambda: "")
