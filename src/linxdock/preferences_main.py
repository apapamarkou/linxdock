"""Entry point for the linxdock-preferences standalone application."""

import logging
import sys

from PyQt6.QtCore import QByteArray
from PyQt6.QtGui import QIcon
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import QApplication

from .config import load_config
from .preferences import PreferencesDialog

logger = logging.getLogger(__name__)

_SERVER_NAME = "linxdock-preferences"
_RAISE_MSG = b"raise"


def _try_raise_existing() -> bool:
    """Connect to a running instance and send a raise message.

    Returns True if a running instance was found and signalled.
    """
    socket = QLocalSocket()
    socket.connectToServer(_SERVER_NAME)
    if socket.waitForConnected(500):
        socket.write(QByteArray(_RAISE_MSG))
        socket.flush()
        socket.waitForBytesWritten(500)
        socket.disconnectFromServer()
        return True
    return False


def main() -> None:
    """Main entry point for linxdock-preferences."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )

    app = QApplication(sys.argv)
    app.setApplicationName("linxdock-preferences")
    app.setDesktopFileName("linxdock-preferences")
    app.setWindowIcon(QIcon.fromTheme("linxdock-preferences"))
    app.setOrganizationName("linxdock")
    sys.exit(run(app))


def run(app: QApplication) -> int:
    """Run Preferences as a single instance; raise the existing one if any."""
    # Prevent the app from quitting when the dialog is closed while the server
    # is still listening for raise requests.
    app.setQuitOnLastWindowClosed(False)

    # Single-instance check: if another instance is already running, raise it
    # and exit.
    if _try_raise_existing():
        logger.info("Preferences window already open; raised existing instance.")
        return 0

    # First instance: start the local server before showing the window.
    server = QLocalServer()
    QLocalServer.removeServer(_SERVER_NAME)  # clean up stale socket file
    if not server.listen(_SERVER_NAME):
        logger.warning("Could not start local server: %s", server.errorString())

    config = load_config()
    dialog = PreferencesDialog(config)

    def _on_new_connection() -> None:
        conn = server.nextPendingConnection()
        if conn is None:
            return
        conn.waitForReadyRead(300)
        msg = bytes(conn.readAll())
        conn.disconnectFromServer()
        if msg == _RAISE_MSG:
            logger.info("Received raise request; bringing window to front.")
            dialog.show()
            dialog.raise_()
            dialog.activateWindow()

    server.newConnection.connect(_on_new_connection)

    def _on_finished(result: int) -> None:
        server.close()
        QLocalServer.removeServer(_SERVER_NAME)
        app.quit()

    dialog.finished.connect(_on_finished)
    dialog.show()

    return app.exec()


if __name__ == "__main__":
    main()
