"""Open URIs in the default file manager."""

import logging
import os
import subprocess

logger = logging.getLogger(__name__)

_STRIPPED_ENV = "QT_WAYLAND_SHELL_INTEGRATION"


def _clean_env() -> dict:
    env = os.environ.copy()
    env.pop(_STRIPPED_ENV, None)
    return env


def _open_with_gio_handler(uri: str) -> bool:
    """Launch the inode/directory default handler with uri; True on success."""
    try:
        from gi.repository import Gio
    except ImportError:
        return False
    try:
        app = Gio.AppInfo.get_default_for_type("inode/directory", False)
        if app is None:
            return False
        context = Gio.AppLaunchContext.new()
        context.unsetenv(_STRIPPED_ENV)
        return bool(app.launch_uris([uri], context))
    except Exception as exc:  # GLib.Error and friends
        logger.warning("Gio launch of %s failed: %s", uri, exc)
        return False


def open_uri(uri: str) -> bool:
    """Open uri in the default file manager; returns True if a launcher started.

    Order: Gio default handler for inode/directory, ``gio open``, ``xdg-open``.
    """
    if _open_with_gio_handler(uri):
        logger.info("Opened %s via Gio default handler", uri)
        return True
    env = _clean_env()
    for cmd in (["gio", "open", uri], ["xdg-open", uri]):
        try:
            subprocess.Popen(cmd, env=env, start_new_session=True)
            logger.info("Opened %s via %s", uri, cmd[0])
            return True
        except OSError as exc:
            logger.debug("%s unavailable for %s: %s", cmd[0], uri, exc)
    logger.warning("No launcher could open %s", uri)
    return False
