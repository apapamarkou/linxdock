"""LayerShellQt integration for proper Wayland dock positioning."""

import ctypes
import logging
import os
import re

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
_lib_soname = None
_lib_rejected = False  # library loaded but version unsupported
_version_info = None  # cached detect_layer_shell_version() result

# layer-shell-qt builds linked against Qt5 export a different runtime ABI and
# cannot be used from a Qt6/PyQt6 process. Qt6 and unversioned builds are OK.
MIN_SUPPORTED_QT_MAJOR = 6


# Sonames tried in order; layer-shell-qt ships different minor versions.
_SONAMES = (
    "libLayerShellQtInterface.so.6",
    "libLayerShellQtInterface.so.5",
    "libLayerShellQtInterface.so",
)

# Extra absolute directories probed beyond the default dlopen search path,
# so the failure log can state exactly where the library was looked for.
_EXTRA_LIB_DIRS = (
    "/usr/lib",
    "/usr/lib64",
    "/usr/lib/x86_64-linux-gnu",
    "/usr/local/lib",
    "/usr/lib/aarch64-linux-gnu",
)


def _log_fallback(reason: str, details: list[str]):
    """Log a clear, actionable diagnostic for a layer-shell fallback.

    Emits one warning block: the reason, the probed library/symbol details,
    and the consequence (which fallback path the dock now uses).
    """
    version = _version_info or {}
    lines = [f"LayerShellQt: {reason}"]
    lines.append(
        f"  library probed: sonames={', '.join(_SONAMES)}"
        f"{' (loaded ' + _lib_soname + ')' if _lib_soname else ' (none loaded)'}"
    )
    lines.append(f"  extra dirs probed: {', '.join(_EXTRA_LIB_DIRS)}")
    if version:
        lines.append(
            f"  version info: {version.get('description', 'unknown')} "
            f"(source: {version.get('source', 'none')})"
        )
    lines.extend(details)
    lines.append(
        "  fallback: dock runs in normal (X11-style) window mode; "
        "the screen edge is not reserved and positioning may be less exact. "
        "Install/rebuild layer-shell-qt (Qt6) to enable layer-shell."
    )
    logger.warning("\n".join(lines))


def _get_lib():
    global _lib, _lib_soname, _lib_rejected
    if _lib is None and not _lib_rejected:
        last_err = None
        tried = []
        for name in _SONAMES:
            for target in (name,) + tuple(
                os.path.join(d, name) for d in _EXTRA_LIB_DIRS
            ):
                tried.append(target)
                try:
                    _lib = ctypes.CDLL(target)
                    _lib_soname = name
                    break
                except OSError as e:
                    last_err = e
            if _lib is not None:
                break
        if _lib is None:
            _log_fallback(
                "library could not be loaded; layer-shell integration disabled",
                [f"  last loader error: {last_err}"],
            )
            _lib_rejected = True
        else:
            logger.debug(f"LayerShellQt loaded via {_lib_soname}")
            info = detect_layer_shell_version(_lib)
            if not info["supported"]:
                _log_fallback(
                    f"loaded library is not supported: layer-shell-qt "
                    f"{info['description']} found, but this dock needs "
                    f"Qt{MIN_SUPPORTED_QT_MAJOR}+",
                    ["  loaded library was rejected and unloaded"],
                )
                _lib_rejected = True
                _lib = None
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


def _find_layer_shell_symbol(lib, names, description: str = ""):
    """Find the first resolvable symbol from a list of candidate name variants.

    Tries each mangled name in order (library-local lookup first, then the
    global symbol table via ``_resolve``) and returns the first non-null
    pointer, or None when no variant exists. Logs the candidates tried on
    failure so version/ABI mismatches in layer-shell-qt are diagnosable.

    Args:
        lib: CDLL handle for libLayerShellQtInterface.
        names: iterable of candidate mangled symbol names (bytes).
        description: short human-readable name used in the failure log.

    Returns:
        Symbol address, or None if no candidate resolves.
    """
    for name in names:
        ptr = _resolve(lib, name)
        if ptr:
            return ptr
    label = description or (names[0].decode(errors="replace") if names else "symbol")
    tried = ", ".join(n.decode(errors="replace") for n in names) or "(no candidates)"
    logger.warning(
        f"LayerShellQt: symbol '{label}' not found in "
        f"{_lib_soname or 'unversioned'} build (tried: {tried})"
    )
    return None


# Symbol names are constructed from demangled parts (namespace/class/method
# plus argument encodings) rather than hardcoded as single mangled strings,
# so ABI/argument-type differences between layer-shell-qt versions can be
# covered by trying several encodings per method. See Requirements 8.
_NS_CLASS_PREFIX = b"_ZN12LayerShellQt6Window"


def _mangled_names(method: bytes, arg_variants) -> list:
    """Build candidate mangled names for a LayerShellQt::Window method.

    Args:
        method: method name, e.g. b"setAnchors".
        arg_variants: iterable of argument-list encodings (bytes), most
            likely first. E.g. the QFlags<Anchor> form and a plain int form.
    """
    prefix = _NS_CLASS_PREFIX + str(len(method)).encode() + method
    return [prefix + b"E" + args for args in arg_variants]


# Argument encodings seen across layer-shell-qt versions:
# - enum/QFlags passed as their scoped type (older/current API)
# - enum/QFlags passed as plain int (newer Qt6-style overload)
# - QSize passed by const-ref vs by value
_SYM_GET = _mangled_names(b"get", [b"P7QWindow"])
_SYM_SET_ANCHORS = _mangled_names(b"setAnchors", [b"6QFlagsINS0_6AnchorEE", b"i"])
_SYM_SET_LAYER = _mangled_names(b"setLayer", [b"NS0_5LayerE", b"i"])
_SYM_SET_ZONE = _mangled_names(b"setExclusiveZone", [b"i"])
_SYM_SET_SIZE = _mangled_names(b"setDesiredSize", [b"RK5QSize", b"5QSize"])
_SYM_SET_KB = _mangled_names(
    b"setKeyboardInteractivity", [b"NS0_21KeyboardInteractivityE", b"i"]
)

# Function spec table: key -> (symbol names, CFUNCTYPE signature, description).
_SYMBOL_SPECS = {
    "get": (
        _SYM_GET,
        (ctypes.c_void_p, ctypes.c_void_p),
        "Window::get",
    ),
    "set_anchors": (
        _SYM_SET_ANCHORS,
        (None, ctypes.c_void_p, ctypes.c_uint),
        "Window::setAnchors",
    ),
    "set_layer": (
        _SYM_SET_LAYER,
        (None, ctypes.c_void_p, ctypes.c_uint),
        "Window::setLayer",
    ),
    "set_zone": (
        _SYM_SET_ZONE,
        (None, ctypes.c_void_p, ctypes.c_int),
        "Window::setExclusiveZone",
    ),
    "set_size": (
        _SYM_SET_SIZE,
        (None, ctypes.c_void_p, ctypes.POINTER(_QSize)),
        "Window::setDesiredSize",
    ),
    "set_kb": (
        _SYM_SET_KB,
        (None, ctypes.c_void_p, ctypes.c_uint),
        "Window::setKeyboardInteractivity",
    ),
}


def detect_layer_shell_version(lib=None):
    """Detect the layer-shell-qt build info from the loaded library.

    The library does not export a plain version symbol, so the version is
    inferred from two graceful sources (Requirement 8):
      * the soname it was found under (Qt major: ``.so.5`` vs ``.so.6``), and
      * the exported symbol set (whether the QFlags<Anchor>-encoded or the
        int-encoded ``setAnchors`` mangled variant resolves), which reports
        the ABI flavour the build was compiled against.

    Results are cached in ``_version_info``. Callers that get
    ``supported=False`` should fall back to normal/X11 window mode.

    Args:
        lib: CDLL handle for libLayerShellQtInterface (defaults to the
            already-loaded one; not loaded implicitly to avoid recursion).

    Returns:
        dict with keys: qt_major (int|None), abi ("qflags"|"int"|None),
        soname, description (str), supported (bool), source (str).
    """
    global _version_info
    if _version_info is not None:
        return _version_info
    if lib is None:
        lib = _lib
    info = {
        "qt_major": None,
        "abi": None,
        "soname": _lib_soname,
        "description": "unknown",
        "supported": False,
        "source": "none",
    }
    if lib is None:
        _version_info = info
        return info

    # Qt major from the soname suffix (e.g. libLayerShellQtInterface.so.6).
    qt_major = None
    if _lib_soname:
        m = re.search(r"\.so\.(\d+)$", _lib_soname)
        if m:
            qt_major = int(m.group(1))
    if qt_major is None and _resolve(lib, _SYM_SET_ANCHORS[1]):
        qt_major = 6  # int-encoded overloads only exist in Qt6-era builds

    abi = None
    if _resolve(lib, _SYM_SET_ANCHORS[0]):
        abi = "qflags"
    elif _resolve(lib, _SYM_SET_ANCHORS[1]):
        abi = "int"
    elif _resolve(lib, _SYM_GET[0]):
        abi = "int"  # API present but setAnchors encoding unknown

    supported = bool(
        (qt_major is None or qt_major >= MIN_SUPPORTED_QT_MAJOR)
        and (abi is not None or _resolve(lib, _SYM_GET[0]))
    )
    info.update(
        qt_major=qt_major,
        abi=abi,
        supported=supported,
        source=f"soname={_lib_soname or 'unversioned'} + symbol set",
        description=(
            f"Qt{qt_major} build, {abi or 'no'} setAnchors ABI"
            if qt_major is not None
            else "unversioned build"
        ),
    )
    _version_info = info
    logger.info(
        f"LayerShellQt version detected: {info['description']} "
        f"(via {info['source']}, supported={info['supported']})"
    )
    return info


def get_layer_shell_version():
    """Return the cached layer-shell-qt version info, detecting if needed."""
    if _version_info is None:
        lib = _get_lib()
        if lib is not None:
            detect_layer_shell_version(lib)
    return _version_info or {
        "qt_major": None,
        "abi": None,
        "soname": None,
        "description": "not loaded",
        "supported": False,
        "source": "none",
    }


def _load_functions(lib, required, optional=(), fail_msg=None):
    """Resolve and wrap LayerShellQt functions via the shared symbol helper.

    Resolves the ``required`` keys first and returns None (after logging an
    aggregated fallback diagnostic) when any is missing. Then resolves
    ``optional`` keys, wrapping missing ones as None. Returns a dict of
    callables.
    """
    fns = {}
    missing = []
    for key in required:
        names, params, desc = _SYMBOL_SPECS[key]
        ptr = _find_layer_shell_symbol(lib, names, desc)
        if not ptr:
            missing.append(desc)
            continue
        fns[key] = ctypes.CFUNCTYPE(*params)(ptr)
    if missing:
        _log_fallback(
            (fail_msg or "could not resolve required LayerShellQt symbols")
            + f": {', '.join(missing)}",
            [
                (
                    "  the installed layer-shell-qt build exports a different "
                    "symbol set than any known variant"
                ),
            ],
        )
        return None
    for key in optional:
        names, params, desc = _SYMBOL_SPECS[key]
        ptr = _find_layer_shell_symbol(lib, names, desc)
        fns[key] = ctypes.CFUNCTYPE(*params)(ptr) if ptr else None
    return fns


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

    fns = _load_functions(
        lib,
        ("get", "set_anchors", "set_layer", "set_zone"),
        ("set_size", "set_kb"),
        fail_msg="Could not resolve required LayerShellQt symbols",
    )
    if fns is None:
        return False

    get_fn = fns["get"]
    set_anchors = fns["set_anchors"]
    set_layer = fns["set_layer"]
    set_zone = fns["set_zone"]
    set_size = fns["set_size"]
    set_kb = fns["set_kb"]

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

    fns = _load_functions(
        lib,
        ("get", "set_kb"),
    )
    if fns is None:
        return False

    get_fn = fns["get"]
    set_kb = fns["set_kb"]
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

    fns = _load_functions(
        lib,
        ("get", "set_anchors", "set_layer", "set_zone"),
        ("set_kb", "set_size"),
        fail_msg="apply_overlay: could not resolve required LayerShellQt symbols",
    )
    if fns is None:
        return False

    get_fn = fns["get"]
    set_anchors = fns["set_anchors"]
    set_layer = fns["set_layer"]
    set_zone = fns["set_zone"]
    set_kb = fns["set_kb"]
    set_size = fns["set_size"]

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

    fns = _load_functions(
        lib,
        ("get", "set_anchors", "set_layer", "set_zone", "set_size"),
        ("set_kb",),
        fail_msg="apply_dialog_layer: could not resolve LayerShellQt symbols",
    )
    if fns is None:
        return False

    get_fn = fns["get"]
    set_anchors = fns["set_anchors"]
    set_layer = fns["set_layer"]
    set_zone = fns["set_zone"]
    set_kb = fns["set_kb"]
    set_size = fns["set_size"]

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
