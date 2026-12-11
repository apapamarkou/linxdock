"""Window activation, minimization and closing — X11 via python-xlib; Wayland delegates to window_backend."""

import logging

logger = logging.getLogger(__name__)

# Set by KWinBackend on KDE Wayland; None → use X11 path.
window_backend = None

try:
    import Xlib
    import Xlib.display
    import Xlib.protocol.event
    import Xlib.X

    HAS_XLIB = True
except ImportError:
    HAS_XLIB = False


# ------------------------------------------------------------------ #
#  Backend (KWin) delegation
# ------------------------------------------------------------------ #


def _backend_call(name: str, window_id) -> bool:
    if window_backend is None:
        return False
    try:
        return bool(getattr(window_backend, name)(window_id))
    except (AttributeError, RuntimeError) as e:
        logger.error(f"window_backend.{name} failed: {e}")
        return False


# ------------------------------------------------------------------ #
#  X11 helpers
# ------------------------------------------------------------------ #


def _x11_window(window_id):
    display = Xlib.display.Display()
    window = display.create_resource_object("window", int(window_id))
    return display, window


def activate_window(window_id, timestamp=None) -> bool:
    """Raise and focus window_id (int for X11, str for KWin internalId).

    Args:
        window_id: Window identifier (int for X11, UUID string for KWin)
        timestamp: Optional event timestamp for activation token (milliseconds)

    Returns True on success.
    """
    logger.info(
        f"activate_window called with window_id={window_id}, timestamp={timestamp}, backend={window_backend is not None}"
    )

    if window_backend is not None:
        try:
            logger.info(
                f"activate_window: calling backend.activate({window_id}, {timestamp})"
            )
            result = bool(window_backend.activate(window_id, timestamp=timestamp))
            logger.info(f"activate_window: backend.activate returned {result}")
            return result
        except TypeError:
            # Backend doesn't support timestamp parameter (old code)
            logger.info(
                "activate_window: backend doesn't support timestamp, trying without it"
            )
            try:
                result = bool(window_backend.activate(window_id))
                logger.info(
                    f"activate_window: backend.activate (no timestamp) returned {result}"
                )
                return result
            except Exception:
                logger.exception("window_backend.activate failed")
                return False
        except Exception:
            logger.exception("window_backend.activate failed")
            return False

    # X11 path
    if not HAS_XLIB:
        logger.warning("activate_window: no backend and no Xlib")
        return False

    try:
        display, window = _x11_window(window_id)
        root = display.screen().root

        _NET_ACTIVE_WINDOW = display.intern_atom("_NET_ACTIVE_WINDOW")
        # Use timestamp if provided, otherwise CurrentTime
        ts = int(timestamp) if timestamp else Xlib.X.CurrentTime
        event = Xlib.protocol.event.ClientMessage(
            window=window,
            client_type=_NET_ACTIVE_WINDOW,
            data=(32, [2, ts, 0, 0, 0]),
        )
        mask = Xlib.X.SubstructureRedirectMask | Xlib.X.SubstructureNotifyMask
        root.send_event(event, event_mask=mask)
        display.flush()
        display.close()
        logger.debug(f"activate_window X11: {window_id} (timestamp={ts})")
        return True
    except (OSError, ValueError, RuntimeError) as e:
        logger.error(f"activate_window X11 failed for {window_id}: {e}")
        return False


def minimize_window(window_id) -> bool:
    """Minimize window_id (int for X11, str for KWin internalId)."""
    if _backend_call("minimize", window_id):
        return True
    if not HAS_XLIB:
        logger.warning("minimize_window: no backend and no Xlib")
        return False

    try:
        display, window = _x11_window(window_id)
        root = display.screen().root

        # WM_CHANGE_STATE with IconicState (3)
        WM_CHANGE_STATE = display.intern_atom("WM_CHANGE_STATE")
        event = Xlib.protocol.event.ClientMessage(
            window=window,
            client_type=WM_CHANGE_STATE,
            data=(32, [3, 0, 0, 0, 0]),  # 3 = IconicState
        )
        mask = Xlib.X.SubstructureRedirectMask | Xlib.X.SubstructureNotifyMask
        root.send_event(event, event_mask=mask)
        display.flush()
        display.close()
        logger.debug(f"minimize_window X11: {window_id}")
        return True
    except (OSError, ValueError, RuntimeError) as e:
        logger.error(f"minimize_window X11 failed for {window_id}: {e}")
        return False


def close_window(window_id) -> bool:
    """Politely ask window_id to close (int for X11, str for KWin internalId)."""
    if _backend_call("close", window_id):
        return True
    if not HAS_XLIB:
        logger.warning("close_window: no backend and no Xlib")
        return False

    try:
        display, window = _x11_window(window_id)
        root = display.screen().root

        _NET_CLOSE_WINDOW = display.intern_atom("_NET_CLOSE_WINDOW")
        event = Xlib.protocol.event.ClientMessage(
            window=window,
            client_type=_NET_CLOSE_WINDOW,
            data=(32, [Xlib.X.CurrentTime, 1, 0, 0, 0]),
        )
        mask = Xlib.X.SubstructureRedirectMask | Xlib.X.SubstructureNotifyMask
        root.send_event(event, event_mask=mask)
        display.flush()
        display.close()
        logger.debug(f"close_window X11: {window_id}")
        return True
    except (OSError, ValueError, RuntimeError) as e:
        logger.error(f"close_window X11 failed for {window_id}: {e}")
        return False


def get_active_window_id():
    """Return the currently active window id, or None.

    X11: int XID from _NET_ACTIVE_WINDOW. KWin backend: internalId string.
    """
    if window_backend is not None:
        try:
            return window_backend.get_active_window()
        except (AttributeError, RuntimeError) as e:
            logger.error(f"window_backend.get_active_window failed: {e}")
            return None

    if not HAS_XLIB:
        return None

    try:
        display = Xlib.display.Display()
        root = display.screen().root
        atom = display.intern_atom("_NET_ACTIVE_WINDOW")
        prop = root.get_full_property(atom, Xlib.X.AnyPropertyType)
        display.close()
        if prop and prop.value:
            wid = int(prop.value[0])
            return wid if wid != 0 else None
    except (OSError, ValueError, TypeError, AttributeError) as e:
        logger.debug(f"get_active_window_id failed: {e}")
    return None


def is_window_active(window_id) -> bool:
    """True if window_id is the currently active window."""
    active = get_active_window_id()
    return active is not None and str(active) == str(window_id)


def default_file_manager_desktop_id() -> str:
    """Desktop id (without ``.desktop``) of the inode/directory handler, or ''."""
    try:
        from gi.repository import Gio

        app = Gio.AppInfo.get_default_for_type("inode/directory", False)
        app_id = app.get_id() if app is not None else None
    except Exception as e:
        logger.debug(f"default_file_manager_desktop_id failed: {e}")
        return ""
    if not app_id:
        return ""
    return app_id[: -len(".desktop")] if app_id.endswith(".desktop") else app_id


def _x11_class_matches(raw, desktop_id: str) -> bool:
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("latin-1", errors="replace")
    classes = {c.lower() for c in str(raw).split("\0") if c}
    wanted = desktop_id.lower()
    return wanted in classes or wanted.rsplit(".", 1)[-1] in classes


def raise_window_for_folder(path, on_not_found=None) -> bool:
    """Restore and raise an existing file manager window showing *path*.

    Matches by the folder name appearing in the window title / KWin caption.
    Returns True if a matching window was found and raised; False if no match
    was found (the caller should then open a new file manager instance).

    Wayland: delegates to window_backend.raise_window_for_folder().
    X11:     iterates _NET_CLIENT_LIST and matches _NET_WM_NAME / WM_NAME.
    """
    from pathlib import Path as _Path

    folder_name = _Path(path).name or str(path)
    desktop_id = default_file_manager_desktop_id()
    if not desktop_id:
        logger.debug("raise_window_for_folder: no default file manager id")
        return False

    if window_backend is not None:
        try:
            if on_not_found is None:
                return bool(
                    window_backend.raise_window_for_folder(folder_name, desktop_id)
                )
            return bool(
                window_backend.raise_window_for_folder(
                    folder_name, desktop_id, on_not_found=on_not_found
                )
            )
        except (AttributeError, RuntimeError) as e:
            logger.error(f"window_backend.raise_window_for_folder failed: {e}")
            return False

    if not HAS_XLIB:
        logger.warning("raise_window_for_folder: no backend and no Xlib")
        return False

    try:
        display = Xlib.display.Display()
        root = display.screen().root

        NET_CLIENT_LIST = display.intern_atom("_NET_CLIENT_LIST")
        prop = root.get_full_property(NET_CLIENT_LIST, Xlib.X.AnyPropertyType)
        if not prop or not prop.value:
            display.close()
            return False

        NET_WM_NAME = display.intern_atom("_NET_WM_NAME")
        WM_NAME = display.intern_atom("WM_NAME")
        NET_WM_STATE = display.intern_atom("_NET_WM_STATE")
        NET_WM_STATE_HIDDEN = display.intern_atom("_NET_WM_STATE_HIDDEN")
        NET_ACTIVE_WINDOW = display.intern_atom("_NET_ACTIVE_WINDOW")
        WM_CLASS = display.intern_atom("WM_CLASS")

        folder_lower = folder_name.lower()
        matched_wid = None

        for wid in prop.value:
            try:
                win = display.create_resource_object("window", int(wid))
                cls_prop = win.get_full_property(WM_CLASS, Xlib.X.AnyPropertyType)
                if not (
                    cls_prop
                    and cls_prop.value
                    and _x11_class_matches(cls_prop.value, desktop_id)
                ):
                    continue
                # Try _NET_WM_NAME (UTF-8) first, fall back to WM_NAME
                title_prop = win.get_full_property(NET_WM_NAME, Xlib.X.AnyPropertyType)
                if title_prop and title_prop.value:
                    raw = title_prop.value
                    title = (
                        raw.decode("utf-8", errors="replace")
                        if isinstance(raw, (bytes, bytearray))
                        else str(raw)
                    )
                else:
                    title_prop2 = win.get_full_property(WM_NAME, Xlib.X.AnyPropertyType)
                    if title_prop2 and title_prop2.value:
                        raw = title_prop2.value
                        title = (
                            raw.decode("latin-1", errors="replace")
                            if isinstance(raw, (bytes, bytearray))
                            else str(raw)
                        )
                    else:
                        continue

                if folder_lower in title.lower():
                    matched_wid = int(wid)
                    break
            except Exception:
                continue

        if matched_wid is None:
            display.close()
            return False

        # Restore from minimized state (_NET_WM_STATE_HIDDEN) if needed
        win = display.create_resource_object("window", matched_wid)
        state_prop = win.get_full_property(NET_WM_STATE, Xlib.X.AnyPropertyType)
        is_hidden = False
        if state_prop and state_prop.value:
            is_hidden = NET_WM_STATE_HIDDEN in list(state_prop.value)

        if is_hidden:
            # Send _NET_WM_STATE remove for _NET_WM_STATE_HIDDEN
            display.intern_atom("WM_CHANGE_STATE")
            unmap_event = Xlib.protocol.event.ClientMessage(
                window=win,
                client_type=NET_WM_STATE,
                data=(32, [0, int(NET_WM_STATE_HIDDEN), 0, 0, 0]),  # 0=remove
            )
            mask = Xlib.X.SubstructureRedirectMask | Xlib.X.SubstructureNotifyMask
            root.send_event(unmap_event, event_mask=mask)

        # Activate (raise + focus)
        activate_event = Xlib.protocol.event.ClientMessage(
            window=win,
            client_type=NET_ACTIVE_WINDOW,
            data=(32, [2, Xlib.X.CurrentTime, 0, 0, 0]),
        )
        mask = Xlib.X.SubstructureRedirectMask | Xlib.X.SubstructureNotifyMask
        root.send_event(activate_event, event_mask=mask)
        display.flush()
        display.close()
        logger.debug(
            f"raise_window_for_folder X11: raised window {matched_wid} for {folder_name!r}"
        )
        return True

    except (OSError, ValueError, RuntimeError) as e:
        logger.error(f"raise_window_for_folder X11 failed: {e}")
        return False
