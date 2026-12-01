"""Window activation — X11 via python-xlib; Wayland delegates to window_backend."""

import logging

logger = logging.getLogger(__name__)

# Set by KWinBackend on KDE Wayland; None → use X11 path.
window_backend = None

try:
    import Xlib
    import Xlib.display
    import Xlib.X
    import Xlib.protocol.event
    HAS_XLIB = True
except ImportError:
    HAS_XLIB = False


def activate_window(window_id) -> bool:
    """Raise and focus window_id (int for X11, str for KWin internalId).

    Returns True on success.
    """
    if window_backend is not None:
        try:
            return window_backend.activate(window_id)
        except Exception as e:
            logger.error(f"window_backend.activate failed: {e}")
            return False

    # X11 path
    if not HAS_XLIB:
        logger.warning("activate_window: no backend and no Xlib")
        return False

    try:
        wid = int(window_id)
        display = Xlib.display.Display()
        window = display.create_resource_object("window", wid)
        root = display.screen().root

        _NET_ACTIVE_WINDOW = display.intern_atom("_NET_ACTIVE_WINDOW")
        event = Xlib.protocol.event.ClientMessage(
            window=window,
            client_type=_NET_ACTIVE_WINDOW,
            data=(32, [2, Xlib.X.CurrentTime, 0, 0, 0]),
        )
        mask = Xlib.X.SubstructureRedirectMask | Xlib.X.SubstructureNotifyMask
        root.send_event(event, event_mask=mask)
        display.flush()
        display.close()
        logger.debug(f"activate_window X11: {wid}")
        return True
    except Exception as e:
        logger.error(f"activate_window X11 failed for {window_id}: {e}")
        return False
