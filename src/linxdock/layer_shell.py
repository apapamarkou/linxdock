"""LayerShellQt integration for proper Wayland dock positioning."""

import ctypes
import logging
import os

logger = logging.getLogger(__name__)

_layer_shell_active = False


def layer_shell_active() -> bool:
    """Return True if layer-shell was successfully applied to the dock window."""
    return _layer_shell_active


class _QSize(ctypes.Structure):
    _fields_ = [("w", ctypes.c_int), ("h", ctypes.c_int)]


# LayerShellQt::Window::Anchor flags
ANCHOR_BOTTOM = 2
ANCHOR_LEFT = 4
ANCHOR_RIGHT = 8
ANCHOR_TOP = 1

# LayerShellQt::Window::Layer
LAYER_TOP = 2

_ANCHOR_MAP = {
    "bottom": ANCHOR_BOTTOM | ANCHOR_LEFT | ANCHOR_RIGHT,
    "top": ANCHOR_TOP | ANCHOR_LEFT | ANCHOR_RIGHT,
    "left": ANCHOR_LEFT | ANCHOR_TOP | ANCHOR_BOTTOM,
    "right": ANCHOR_RIGHT | ANCHOR_TOP | ANCHOR_BOTTOM,
}

_lib = None


def _get_lib():
    global _lib
    if _lib is None:
        try:
            _lib = ctypes.CDLL("libLayerShellQtInterface.so.6")
        except OSError as e:
            logger.warning(f"LayerShellQt not available: {e}")
    return _lib


def _resolve(lib, mangled: bytes):
    """Resolve a mangled symbol from lib."""
    libc = ctypes.CDLL(None)
    libc.dlsym.restype = ctypes.c_void_p
    libc.dlsym.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    ptr = libc.dlsym(ctypes.c_void_p(lib._handle), mangled)
    if not ptr:
        ptr = libc.dlsym(ctypes.c_void_p(None), mangled)
    return ptr


def apply_layer_shell(qwindow, position: str, exclusive_zone: int, size: tuple) -> bool:
    """Anchor a QWindow to a screen edge using wlr-layer-shell via LayerShellQt.

    Args:
        qwindow: PyQt6 QWindow (windowHandle())
        position: 'bottom' | 'top' | 'left' | 'right'
        exclusive_zone: pixels to reserve at the edge (panel_h only, NOT including zoom overflow)
        size: (width, height) — use 0 for the dimension the compositor should stretch

    Returns:
        True on success.
    """
    lib = _get_lib()
    if lib is None:
        return False

    try:
        from PyQt6 import sip

        win_ptr = sip.unwrapinstance(qwindow)
    except (ImportError, RuntimeError) as e:
        logger.warning(f"Could not unwrap QWindow: {e}")
        return False

    # Required symbols — verified against /usr/lib/libLayerShellQtInterface.so.6
    get_ptr = _resolve(lib, b"_ZN12LayerShellQt6Window3getEP7QWindow")
    anchors_ptr = _resolve(
        lib, b"_ZN12LayerShellQt6Window10setAnchorsE6QFlagsINS0_6AnchorEE"
    )
    layer_ptr = _resolve(lib, b"_ZN12LayerShellQt6Window8setLayerENS0_5LayerE")
    zone_ptr = _resolve(lib, b"_ZN12LayerShellQt6Window16setExclusiveZoneEi")

    if not all([get_ptr, anchors_ptr, layer_ptr, zone_ptr]):
        logger.warning("Could not resolve required LayerShellQt symbols")
        return False

    # Optional symbols
    size_ptr = _resolve(lib, b"_ZN12LayerShellQt6Window14setDesiredSizeERK5QSize")
    kb_ptr = _resolve(
        lib,
        b"_ZN12LayerShellQt6Window24setKeyboardInteractivityENS0_21KeyboardInteractivityE",
    )

    if not size_ptr:
        logger.warning(
            "LayerShellQt: setDesiredSize symbol not found; size hint skipped"
        )
    if not kb_ptr:
        logger.warning(
            "LayerShellQt: setKeyboardInteractivity symbol not found; left-click delivery may be unreliable"
        )

    get_fn = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)(get_ptr)
    set_anchors = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint)(anchors_ptr)
    set_layer = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint)(layer_ptr)
    set_zone = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_int)(zone_ptr)
    set_size = (
        ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.POINTER(_QSize))(size_ptr)
        if size_ptr
        else None
    )
    set_kb = (
        ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint)(kb_ptr)
        if kb_ptr
        else None
    )

    lsw = get_fn(win_ptr)
    if not lsw:
        logger.warning(
            "LayerShellQt::Window::get returned null — layer-shell protocol may not be active"
        )
        return False

    anchors = _ANCHOR_MAP.get(position, ANCHOR_BOTTOM | ANCHOR_LEFT | ANCHOR_RIGHT)
    set_layer(lsw, LAYER_TOP)
    set_anchors(lsw, anchors)
    set_zone(lsw, exclusive_zone)

    if set_size:
        sz = _QSize(size[0], size[1])
        set_size(lsw, ctypes.byref(sz))

    if set_kb:
        # LINXDOCK_KB=none -> KeyboardInteractivity::None: the dock never takes
        # activation on click, so it cannot compete with the window we raise.
        _kb = 0 if os.environ.get("LINXDOCK_KB", "").lower() == "none" else 2
        set_kb(lsw, _kb)  # 2 = OnDemand

    logger.info(
        f"LayerShellQt applied: position={position}, anchors={anchors:#x}, "
        f"exclusive_zone={exclusive_zone}, size={size}"
    )
    global _layer_shell_active
    _layer_shell_active = True
    return True


def set_keyboard_interactivity(qwindow, mode: int) -> bool:
    """Change keyboard interactivity on an existing layer-shell surface.

    mode: 0=None, 1=Exclusive, 2=OnDemand
    Call with mode=0 after processing a click so the dock releases keyboard focus,
    allowing the target window to receive it cleanly.
    """
    lib = _get_lib()
    if lib is None:
        return False
    try:
        from PyQt6 import sip

        win_ptr = sip.unwrapinstance(qwindow)
    except (ImportError, RuntimeError):
        return False

    get_ptr = _resolve(lib, b"_ZN12LayerShellQt6Window3getEP7QWindow")
    kb_ptr = _resolve(
        lib,
        b"_ZN12LayerShellQt6Window24setKeyboardInteractivityENS0_21KeyboardInteractivityE",
    )
    if not get_ptr or not kb_ptr:
        return False

    get_fn = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)(get_ptr)
    set_kb = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint)(kb_ptr)
    lsw = get_fn(win_ptr)
    if not lsw:
        return False
    set_kb(lsw, mode)
    return True


# OVERLAY layer index
LAYER_OVERLAY = 3


def apply_overlay(qwindow) -> bool:
    """Configure a QWindow as a full-screen transparent OVERLAY layer-shell surface.

    Anchors: all four edges. Layer: OVERLAY (3). ExclusiveZone: -1.
    KeyboardInteractivity: OnDemand (2). DesiredSize: (0, 0).

    Returns True on success, False on failure (caller should fall back gracefully).
    """
    lib = _get_lib()
    if lib is None:
        return False

    try:
        from PyQt6 import sip

        win_ptr = sip.unwrapinstance(qwindow)
    except (ImportError, RuntimeError) as e:
        logger.warning(f"apply_overlay: could not unwrap QWindow: {e}")
        return False

    get_ptr = _resolve(lib, b"_ZN12LayerShellQt6Window3getEP7QWindow")
    anchors_ptr = _resolve(
        lib, b"_ZN12LayerShellQt6Window10setAnchorsE6QFlagsINS0_6AnchorEE"
    )
    layer_ptr = _resolve(lib, b"_ZN12LayerShellQt6Window8setLayerENS0_5LayerE")
    zone_ptr = _resolve(lib, b"_ZN12LayerShellQt6Window16setExclusiveZoneEi")
    kb_ptr = _resolve(
        lib,
        b"_ZN12LayerShellQt6Window24setKeyboardInteractivityENS0_21KeyboardInteractivityE",
    )
    size_ptr = _resolve(lib, b"_ZN12LayerShellQt6Window14setDesiredSizeERK5QSize")

    if not all([get_ptr, anchors_ptr, layer_ptr, zone_ptr]):
        logger.warning("apply_overlay: could not resolve required LayerShellQt symbols")
        return False

    get_fn = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)(get_ptr)
    set_anchors = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint)(anchors_ptr)
    set_layer = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint)(layer_ptr)
    set_zone = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_int)(zone_ptr)
    set_kb = (
        ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint)(kb_ptr)
        if kb_ptr
        else None
    )
    set_size = (
        ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.POINTER(_QSize))(size_ptr)
        if size_ptr
        else None
    )

    lsw = get_fn(win_ptr)
    if not lsw:
        logger.warning("apply_overlay: LayerShellQt::Window::get returned null")
        return False

    all_anchors = ANCHOR_TOP | ANCHOR_BOTTOM | ANCHOR_LEFT | ANCHOR_RIGHT
    set_layer(lsw, LAYER_OVERLAY)  # 3 = Overlay
    set_anchors(lsw, all_anchors)
    set_zone(lsw, -1)  # -1 = ignore exclusive zones
    if set_kb:
        set_kb(lsw, 2)  # 2 = OnDemand
    if set_size:
        sz = _QSize(0, 0)
        set_size(lsw, ctypes.byref(sz))

    logger.info("apply_overlay: OVERLAY layer-shell surface configured")
    return True


# LayerShellQt::KeyboardInteractivity::OnDemand
_KB_ON_DEMAND = 2


def apply_dialog_layer(qwindow, size: tuple[int, int]) -> bool:
    """Configure a dialog QWindow as a centered, sized layer surface.

    The process-wide 'layer-shell' Qt integration turns every top-level
    window into a layer surface; without explicit configuration the
    compositor anchors it to all edges (i.e. fullscreen). Setting no
    anchors plus an explicit desired size makes the compositor centre
    the surface, restoring normal dialog behaviour.

    Args:
        qwindow: QWindow of the dialog (call widget.winId() first)
        size: (width, height) of the dialog

    Returns True on success (False → caller should fall back).
    """
    lib = _get_lib()
    if lib is None:
        return False

    try:
        from PyQt6 import sip

        win_ptr = sip.unwrapinstance(qwindow)
    except (ImportError, RuntimeError) as e:
        logger.warning(f"apply_dialog_layer: could not unwrap QWindow: {e}")
        return False

    get_ptr = _resolve(lib, b"_ZN12LayerShellQt6Window3getEP7QWindow")
    anchors_ptr = _resolve(
        lib, b"_ZN12LayerShellQt6Window10setAnchorsE6QFlagsINS0_6AnchorEE"
    )
    layer_ptr = _resolve(lib, b"_ZN12LayerShellQt6Window8setLayerENS0_5LayerE")
    zone_ptr = _resolve(lib, b"_ZN12LayerShellQt6Window16setExclusiveZoneEi")
    kb_ptr = _resolve(
        lib,
        b"_ZN12LayerShellQt6Window24setKeyboardInteractivityENS0_21KeyboardInteractivityE",
    )
    size_ptr = _resolve(lib, b"_ZN12LayerShellQt6Window14setDesiredSizeERK5QSize")

    if not all([get_ptr, anchors_ptr, layer_ptr, zone_ptr, size_ptr]):
        logger.warning("apply_dialog_layer: could not resolve LayerShellQt symbols")
        return False

    get_fn = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)(get_ptr)
    set_anchors = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint)(anchors_ptr)
    set_layer = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint)(layer_ptr)
    set_zone = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_int)(zone_ptr)
    set_kb = (
        ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint)(kb_ptr)
        if kb_ptr
        else None
    )
    set_size = (
        ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.POINTER(_QSize))(size_ptr)
        if size_ptr
        else None
    )

    lsw = get_fn(win_ptr)
    if not lsw:
        logger.warning("apply_dialog_layer: LayerShellQt::Window::get returned null")
        return False

    set_layer(lsw, LAYER_TOP)
    set_anchors(lsw, 0)  # no anchors → compositor centres the surface
    set_zone(lsw, 0)
    if set_kb:
        set_kb(lsw, _KB_ON_DEMAND)  # receive keyboard when clicked
    if set_size:
        sz = _QSize(size[0], size[1])
        set_size(lsw, ctypes.byref(sz))

    logger.info(f"apply_dialog_layer: centred dialog surface {size[0]}x{size[1]}")
    return True
