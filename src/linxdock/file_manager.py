"""Open URIs in the default file manager."""

import logging
import os
import shutil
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


def _default_fm_id() -> str:
    try:
        from gi.repository import Gio

        app = Gio.AppInfo.get_default_for_type("inode/directory", False)
        app_id = app.get_id() if app is not None else ""
        return app_id.lower() if isinstance(app_id, str) else ""
    except Exception:
        return ""


def _open_with_dolphin(uri: str) -> bool:
    """Open uri in a new Dolphin window.

    Without ``--new-window`` Dolphin reuses a window already showing the URL
    and asks for activation, which Wayland compositors refuse without a token,
    so the click appears to do nothing.
    """
    if "dolphin" not in _default_fm_id() or not shutil.which("dolphin"):
        return False
    try:
        subprocess.Popen(
            ["dolphin", "--new-window", uri],
            env=_clean_env(),
            start_new_session=True,
        )
        logger.info("Opened %s via dolphin --new-window", uri)
        return True
    except OSError as exc:
        logger.debug("dolphin launch failed for %s: %s", uri, exc)
        return False


def open_uri(uri: str) -> bool:
    """Open uri in the default file manager; returns True if a launcher started.

    Order: new Dolphin window (when default), Gio default handler for inode/directory, ``gio open``, ``xdg-open``.
    """
    if _open_with_dolphin(uri):
        return True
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



def open_trash() -> bool:
    """Open the trash view in the default file manager."""
    # Dolphin reads "trash:///" as a relative local path and opens the
    # current directory; it needs "trash:/".
    if _open_with_dolphin("trash:/"):
        return True
    return open_uri("trash:///")
