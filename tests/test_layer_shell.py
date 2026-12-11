"""Unit tests for _find_layer_shell_symbol using mocked ctypes (Task 3.2.7).

Covers:
- symbol found successfully
- symbol not found (fallback / returns None + logs warning)
- multiple symbol name variants tried in order
- version detection behavior (Qt5 rejected, Qt6 accepted, cached)
"""

from unittest.mock import MagicMock, patch

import pytest

from linxdock import layer_shell

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class _FakeLib:
    """Minimal stand-in for a ctypes.CDLL handle."""

    _handle = 0xCAFE


def _stub_resolve(found: dict):
    """Return a _resolve replacement that answers from *found* (mangled -> ptr)."""

    def _resolve(lib, mangled):
        return found.get(mangled)

    return _resolve


# ---------------------------------------------------------------------------
# 1. Symbol found successfully
# ---------------------------------------------------------------------------


def test_symbol_found_returns_ptr(monkeypatch):
    """When a candidate name resolves, its address is returned immediately."""
    target = b"_ZN12LayerShellQt6Window3getEP7QWindow"
    monkeypatch.setattr(layer_shell, "_resolve", _stub_resolve({target: 0xDEAD}))

    ptr = layer_shell._find_layer_shell_symbol(_FakeLib(), [target], "Window::get")

    assert ptr == 0xDEAD


def test_symbol_found_via_ctypes_cdll_mock():
    """Verify the lookup path works when ctypes.CDLL itself is mocked out."""
    target = b"_ZN12LayerShellQt6Window3getEP7QWindow"

    mock_lib = MagicMock()
    mock_lib._handle = 0xABCD

    with patch("linxdock.layer_shell._resolve", return_value=0x5678):
        ptr = layer_shell._find_layer_shell_symbol(mock_lib, [target], "Window::get")

    assert ptr == 0x5678


# ---------------------------------------------------------------------------
# 2. Symbol not found — fallback behaviour
# ---------------------------------------------------------------------------


def test_symbol_not_found_returns_none(monkeypatch, caplog):
    """When no candidate resolves, None is returned and a warning is emitted."""
    monkeypatch.setattr(layer_shell, "_resolve", _stub_resolve({}))

    with caplog.at_level("WARNING"):
        ptr = layer_shell._find_layer_shell_symbol(
            _FakeLib(), [b"nope_a", b"nope_b"], "Window::setLayer"
        )

    assert ptr is None
    assert "Window::setLayer" in caplog.text


def test_symbol_not_found_logs_description_as_label(monkeypatch, caplog):
    monkeypatch.setattr(layer_shell, "_resolve", _stub_resolve({}))

    with caplog.at_level("WARNING"):
        layer_shell._find_layer_shell_symbol(_FakeLib(), [b"miss"], "MyFunc")

    assert "MyFunc" in caplog.text


def test_symbol_not_found_uses_first_name_as_label_when_no_description(
    monkeypatch, caplog
):
    monkeypatch.setattr(layer_shell, "_resolve", _stub_resolve({}))

    with caplog.at_level("WARNING"):
        layer_shell._find_layer_shell_symbol(_FakeLib(), [b"_ZNfoo"])

    assert "_ZNfoo" in caplog.text


def test_empty_names_returns_none_with_warning(monkeypatch, caplog):
    monkeypatch.setattr(layer_shell, "_resolve", _stub_resolve({}))

    with caplog.at_level("WARNING"):
        ptr = layer_shell._find_layer_shell_symbol(_FakeLib(), [], "empty")

    assert ptr is None
    assert "empty" in caplog.text


# ---------------------------------------------------------------------------
# 3. Multiple symbol name variants tried in order
# ---------------------------------------------------------------------------


def test_first_variant_wins_when_both_resolve(monkeypatch):
    a, b = b"varA", b"varB"
    monkeypatch.setattr(layer_shell, "_resolve", _stub_resolve({a: 0x1, b: 0x2}))

    result = layer_shell._find_layer_shell_symbol(_FakeLib(), [a, b])
    assert result == 0x1


def test_second_variant_used_when_first_missing(monkeypatch):
    fallback = b"_ZN12LayerShellQt6Window10setAnchorsEi"  # int-encoded variant
    monkeypatch.setattr(layer_shell, "_resolve", _stub_resolve({fallback: 0x99}))

    ptr = layer_shell._find_layer_shell_symbol(
        _FakeLib(), layer_shell._SYM_SET_ANCHORS, "Window::setAnchors"
    )
    assert ptr == 0x99


def test_all_variants_logged_when_none_found(monkeypatch, caplog):
    """The warning must list every candidate that was tried."""
    monkeypatch.setattr(layer_shell, "_resolve", _stub_resolve({}))

    with caplog.at_level("WARNING"):
        layer_shell._find_layer_shell_symbol(
            _FakeLib(), [b"sym_v1", b"sym_v2", b"sym_v3"], "multi"
        )

    assert "sym_v1" in caplog.text
    assert "sym_v2" in caplog.text
    assert "sym_v3" in caplog.text


def test_real_sym_set_anchors_has_qflags_and_int_variants():
    """Both QFlags and plain-int encodings must be present in _SYM_SET_ANCHORS."""
    qflags = b"_ZN12LayerShellQt6Window10setAnchorsE6QFlagsINS0_6AnchorEE"
    int_enc = b"_ZN12LayerShellQt6Window10setAnchorsEi"
    assert qflags in layer_shell._SYM_SET_ANCHORS
    assert int_enc in layer_shell._SYM_SET_ANCHORS
    # QFlags variant must come first (preferred)
    assert layer_shell._SYM_SET_ANCHORS.index(
        qflags
    ) < layer_shell._SYM_SET_ANCHORS.index(int_enc)


# ---------------------------------------------------------------------------
# 4. Version detection behaviour
# ---------------------------------------------------------------------------


@pytest.fixture
def clean_lib_state():
    """Reset module-level layer_shell state before/after each test."""
    saved = (
        layer_shell._lib,
        layer_shell._lib_soname,
        layer_shell._lib_rejected,
        layer_shell._version_info,
        layer_shell._layer_shell_active,
    )
    layer_shell._lib = None
    layer_shell._lib_soname = None
    layer_shell._lib_rejected = False
    layer_shell._version_info = None
    layer_shell._layer_shell_active = False
    yield
    (
        layer_shell._lib,
        layer_shell._lib_soname,
        layer_shell._lib_rejected,
        layer_shell._version_info,
        layer_shell._layer_shell_active,
    ) = saved


class _FakeCDLLLib:
    _handle = 0xBEEF


def _mock_cdll(available: set):
    """Return a mock for ctypes.CDLL that only loads names in *available*."""

    def fake_cdll(name):
        if name in available:
            return _FakeCDLLLib()
        raise OSError(f"cannot open {name!r}")

    return fake_cdll


def test_version_detection_qt6_soname_marked_supported(monkeypatch, clean_lib_state):
    """A .so.6 soname → qt_major=6, supported=True."""
    monkeypatch.setattr(
        layer_shell.ctypes, "CDLL", _mock_cdll({"libLayerShellQtInterface.so.6"})
    )
    get_name = layer_shell._SYM_GET[0]
    qflags_name = layer_shell._SYM_SET_ANCHORS[0]
    monkeypatch.setattr(
        layer_shell, "_resolve", _stub_resolve({get_name: 0x1, qflags_name: 0x2})
    )

    lib = layer_shell._get_lib()
    assert lib is not None
    info = layer_shell.detect_layer_shell_version(lib)

    assert info["qt_major"] == 6
    assert info["supported"] is True
    assert layer_shell._lib_rejected is False


def test_version_detection_qt5_soname_rejected(monkeypatch, clean_lib_state, caplog):
    """A .so.5 soname → qt_major=5, supported=False; _get_lib returns None."""
    monkeypatch.setattr(
        layer_shell.ctypes, "CDLL", _mock_cdll({"libLayerShellQtInterface.so.5"})
    )
    get_name = layer_shell._SYM_GET[0]
    qflags_name = layer_shell._SYM_SET_ANCHORS[0]
    monkeypatch.setattr(
        layer_shell, "_resolve", _stub_resolve({get_name: 0x1, qflags_name: 0x2})
    )

    with caplog.at_level("WARNING"):
        lib = layer_shell._get_lib()

    assert lib is None
    assert layer_shell._lib_rejected is True
    assert layer_shell._version_info is not None
    assert layer_shell._version_info["qt_major"] == 5
    assert layer_shell._version_info["supported"] is False
    assert "not supported" in caplog.text


def test_version_detection_result_is_cached(monkeypatch, clean_lib_state):
    """detect_layer_shell_version must not re-probe after the first call."""
    monkeypatch.setattr(
        layer_shell.ctypes, "CDLL", _mock_cdll({"libLayerShellQtInterface.so.6"})
    )
    get_name = layer_shell._SYM_GET[0]
    qflags_name = layer_shell._SYM_SET_ANCHORS[0]
    probe_calls = []

    def counting_resolve(lib, mangled):
        probe_calls.append(mangled)
        return 0x1 if mangled in (get_name, qflags_name) else None

    monkeypatch.setattr(layer_shell, "_resolve", counting_resolve)

    lib = layer_shell._get_lib()
    layer_shell.detect_layer_shell_version(lib)
    after_first = len(probe_calls)

    # second call must reuse cache — no new probes
    layer_shell.detect_layer_shell_version(lib)
    assert len(probe_calls) == after_first


def test_version_detection_no_symbols_unsupported(monkeypatch, clean_lib_state):
    """Library with no recognisable symbols → supported=False, _lib_rejected=True."""
    monkeypatch.setattr(
        layer_shell.ctypes, "CDLL", _mock_cdll({"libLayerShellQtInterface.so.6"})
    )
    monkeypatch.setattr(layer_shell, "_resolve", _stub_resolve({}))

    lib = layer_shell._get_lib()
    assert lib is None
    assert layer_shell._lib_rejected is True
    assert layer_shell._version_info["supported"] is False


def test_version_detection_int_abi_infers_qt6(monkeypatch, clean_lib_state):
    """int-encoded setAnchors + no soname suffix → qt_major inferred as 6."""
    monkeypatch.setattr(
        layer_shell.ctypes, "CDLL", _mock_cdll({"libLayerShellQtInterface.so"})
    )
    get_name = layer_shell._SYM_GET[0]
    int_name = layer_shell._SYM_SET_ANCHORS[1]  # int-encoded variant
    monkeypatch.setattr(
        layer_shell, "_resolve", _stub_resolve({get_name: 0x1, int_name: 0x9})
    )

    lib = layer_shell._get_lib()
    assert lib is not None
    info = layer_shell.detect_layer_shell_version(lib)
    assert info["qt_major"] == 6
    assert info["supported"] is True


# ---------------------------------------------------------------------------
# 5. Module import and public constants (Task 4.2.5)
# ---------------------------------------------------------------------------


def test_module_imports_without_loading_library():
    """Importing layer_shell must not attempt to load libLayerShellQtInterface."""
    import importlib

    import linxdock.layer_shell as fresh

    with patch("linxdock.layer_shell.ctypes.CDLL", side_effect=OSError("no lib")):
        importlib.reload(fresh)

    assert fresh._lib is None  # import itself performs no load
    assert callable(fresh.apply_layer_shell)
    assert callable(fresh.apply_overlay)
    assert callable(fresh.get_layer_shell_version)
    assert callable(fresh.layer_shell_active)


def test_anchor_constants_match_layershellqt_flags():
    assert layer_shell.ANCHOR_TOP == 1
    assert layer_shell.ANCHOR_BOTTOM == 2
    assert layer_shell.ANCHOR_LEFT == 4
    assert layer_shell.ANCHOR_RIGHT == 8
    assert layer_shell.LAYER_TOP == 2
    assert layer_shell.LAYER_OVERLAY == 3


def test_anchor_map_covers_all_positions():
    assert set(layer_shell._ANCHOR_MAP) == {"top", "bottom", "left", "right"}
    # each edge map pins the named edge plus the two perpendicular edges
    assert layer_shell._ANCHOR_MAP["bottom"] == 2 | 4 | 8
    assert layer_shell._ANCHOR_MAP["top"] == 1 | 4 | 8
    assert layer_shell._ANCHOR_MAP["left"] == 4 | 1 | 2
    assert layer_shell._ANCHOR_MAP["right"] == 8 | 1 | 2


def test_sonames_prefer_qt6_first():
    assert layer_shell._SONAMES[0] == "libLayerShellQtInterface.so.6"
    assert layer_shell._SONAMES[1] == "libLayerShellQtInterface.so.5"
    assert "libLayerShellQtInterface.so" in layer_shell._SONAMES


# ---------------------------------------------------------------------------
# 6. Mangled-name generation and symbol spec table
# ---------------------------------------------------------------------------


def test_mangled_names_builds_expected_prefix():
    names = layer_shell._mangled_names(b"setLayer", [b"i"])
    assert names == [b"_ZN12LayerShellQt6Window8setLayerEi"]


def test_mangled_names_one_entry_per_arg_variant():
    names = layer_shell._mangled_names(b"setAnchors", [b"a", b"b"])
    assert len(names) == 2


def test_symbol_specs_cover_all_methods():
    assert set(layer_shell._SYMBOL_SPECS) == {
        "get",
        "set_anchors",
        "set_layer",
        "set_zone",
        "set_size",
        "set_kb",
    }
    for key, (names, params, desc) in layer_shell._SYMBOL_SPECS.items():
        assert isinstance(names, list) and names, key
        assert desc, key


def test_set_size_has_const_ref_and_by_value_variants():
    qsize_ref = b"_ZN12LayerShellQt6Window14setDesiredSizeERK5QSize"
    qsize_val = b"_ZN12LayerShellQt6Window14setDesiredSizeE5QSize"
    assert qsize_ref in layer_shell._SYM_SET_SIZE
    assert qsize_val in layer_shell._SYM_SET_SIZE


def test_get_symbol_takes_qwindow_pointer():
    assert layer_shell._SYM_GET == [b"_ZN12LayerShellQt6Window3getEP7QWindow"]


# ---------------------------------------------------------------------------
# 7. _load_functions: required/optional resolution (Task 4.2.5)
# ---------------------------------------------------------------------------


def _all_specs_ptr(key):
    names, _params, _desc = layer_shell._SYMBOL_SPECS[key]
    return 0x1000 + names[0][-1:][-1] if False else 0x1000  # stable fake ptr


def test_load_functions_resolves_all_keys(monkeypatch):
    def fake_find(lib, names, description=""):
        return 0x1000

    monkeypatch.setattr(layer_shell, "_find_layer_shell_symbol", fake_find)

    fns = layer_shell._load_functions(
        _FakeLib(),
        ("get", "set_anchors", "set_layer", "set_zone"),
        ("set_size", "set_kb"),
    )

    assert fns is not None
    assert set(fns) == {
        "get",
        "set_anchors",
        "set_layer",
        "set_zone",
        "set_size",
        "set_kb",
    }
    for fn in fns.values():
        assert callable(fn)


def test_load_functions_missing_required_returns_none(monkeypatch, caplog):
    def fake_find(lib, names, description=""):
        if names == layer_shell._SYM_SET_LAYER:
            return None  # setLayer missing
        return 0x1000

    monkeypatch.setattr(layer_shell, "_find_layer_shell_symbol", fake_find)

    with caplog.at_level("WARNING"):
        fns = layer_shell._load_functions(
            _FakeLib(),
            ("get", "set_anchors", "set_layer", "set_zone"),
            (),
            fail_msg="Could not resolve required LayerShellQt symbols",
        )

    assert fns is None
    assert "Could not resolve required" in caplog.text
    assert "Window::setLayer" in caplog.text


def test_load_functions_optional_missing_is_none(monkeypatch):
    def fake_find(lib, names, description=""):
        if names in (layer_shell._SYM_SET_SIZE, layer_shell._SYM_SET_KB):
            return None
        return 0x1000

    monkeypatch.setattr(layer_shell, "_find_layer_shell_symbol", fake_find)

    fns = layer_shell._load_functions(
        _FakeLib(),
        ("get", "set_anchors"),
        ("set_size", "set_kb"),
    )

    assert fns is not None
    assert fns["get"] is not None
    assert fns["set_size"] is None
    assert fns["set_kb"] is None


# ---------------------------------------------------------------------------
# 8. apply_layer_shell / apply_overlay with fully mocked backend
# ---------------------------------------------------------------------------


def _mock_fns():
    """Function table where every entry records its calls."""
    return {
        key: MagicMock(name=key, return_value=0x777)
        for key in ("get", "set_anchors", "set_layer", "set_zone", "set_size", "set_kb")
    }


def _patch_apply_backend(monkeypatch, fns, win_ptr=0x1234):
    monkeypatch.setattr(layer_shell, "_get_lib", lambda: _FakeLib())
    monkeypatch.setattr(layer_shell, "_load_functions", lambda *a, **k: dict(fns))

    class _Sip:
        @staticmethod
        def unwrapinstance(obj):
            return win_ptr

    monkeypatch.setattr("PyQt6.sip", _Sip, raising=False)
    import sys

    monkeypatch.setitem(sys.modules, "PyQt6.sip", _Sip)
    # also ensure "from PyQt6 import sip" finds our stub on the package
    import PyQt6

    monkeypatch.setattr(PyQt6, "sip", _Sip, raising=False)


def test_apply_layer_shell_success_bottom(monkeypatch, clean_lib_state):
    fns = _mock_fns()
    _patch_apply_backend(monkeypatch, fns)

    ok = layer_shell.apply_layer_shell(object(), "bottom", 42, (0, 60))

    assert ok is True
    assert layer_shell.layer_shell_active() is True
    fns["get"].assert_called_once_with(0x1234)
    fns["set_layer"].assert_called_once_with(0x777, layer_shell.LAYER_TOP)
    fns["set_anchors"].assert_called_once_with(0x777, 2 | 4 | 8)
    fns["set_zone"].assert_called_once_with(0x777, 42)
    fns["set_size"].assert_called_once()  # byref(QSize)
    assert fns["set_size"].call_args[0][0] is not None


def test_apply_layer_shell_anchor_per_position(monkeypatch, clean_lib_state):
    for position, expected in (
        ("top", 1 | 4 | 8),
        ("left", 4 | 1 | 2),
        ("right", 8 | 1 | 2),
    ):
        fns = _mock_fns()
        _patch_apply_backend(monkeypatch, fns)
        ok = layer_shell.apply_layer_shell(object(), position, 10, (0, 50))
        assert ok is True, position
        fns["set_anchors"].assert_called_once_with(0x777, expected)


def test_apply_layer_shell_unknown_position_defaults_to_bottom(
    monkeypatch, clean_lib_state
):
    fns = _mock_fns()
    _patch_apply_backend(monkeypatch, fns)

    ok = layer_shell.apply_layer_shell(object(), "diagonal", 5, (0, 50))

    assert ok is True
    fns["set_anchors"].assert_called_once_with(0x777, 2 | 4 | 8)


def test_apply_layer_shell_kb_none_env(monkeypatch, clean_lib_state):
    fns = _mock_fns()
    _patch_apply_backend(monkeypatch, fns)
    monkeypatch.setenv("LINXDOCK_KB", "none")

    layer_shell.apply_layer_shell(object(), "bottom", 10, (0, 50))

    fns["set_kb"].assert_called_once_with(0x777, 0)  # KeyboardInteractivity::None


def test_apply_layer_shell_kb_default_ondemand(monkeypatch, clean_lib_state):
    fns = _mock_fns()
    _patch_apply_backend(monkeypatch, fns)
    monkeypatch.delenv("LINXDOCK_KB", raising=False)

    layer_shell.apply_layer_shell(object(), "bottom", 10, (0, 50))

    fns["set_kb"].assert_called_once_with(0x777, 2)  # OnDemand


def test_apply_layer_shell_lib_none_returns_false(monkeypatch, clean_lib_state):
    monkeypatch.setattr(layer_shell, "_get_lib", lambda: None)

    assert layer_shell.apply_layer_shell(object(), "bottom", 10, (0, 50)) is False
    assert layer_shell.layer_shell_active() is False


def test_apply_layer_shell_missing_required_symbols_returns_false(
    monkeypatch, clean_lib_state
):
    _patch_apply_backend(monkeypatch, _mock_fns())
    monkeypatch.setattr(layer_shell, "_load_functions", lambda *a, **k: None)

    assert layer_shell.apply_layer_shell(object(), "bottom", 10, (0, 50)) is False
    assert layer_shell.layer_shell_active() is False


def test_apply_layer_shell_get_returns_null(monkeypatch, clean_lib_state, caplog):
    fns = _mock_fns()
    fns["get"].return_value = 0
    _patch_apply_backend(monkeypatch, fns)

    with caplog.at_level("WARNING"):
        ok = layer_shell.apply_layer_shell(object(), "bottom", 10, (0, 50))

    assert ok is False
    assert "returned null" in caplog.text
    fns["set_layer"].assert_not_called()


def test_apply_layer_shell_sip_unwrap_failure(monkeypatch, clean_lib_state, caplog):
    _patch_apply_backend(monkeypatch, _mock_fns())

    class _BadSip:
        @staticmethod
        def unwrapinstance(obj):
            raise RuntimeError("not a QWindow")

    import PyQt6

    monkeypatch.setattr(PyQt6, "sip", _BadSip, raising=False)
    import sys

    monkeypatch.setitem(sys.modules, "PyQt6.sip", _BadSip)

    with caplog.at_level("WARNING"):
        ok = layer_shell.apply_layer_shell(object(), "bottom", 10, (0, 50))

    assert ok is False
    assert "unwrap" in caplog.text


def test_apply_overlay_success(monkeypatch, clean_lib_state):
    fns = _mock_fns()
    _patch_apply_backend(monkeypatch, fns)

    ok = layer_shell.apply_overlay(object())

    assert ok is True
    fns["set_layer"].assert_called_once_with(0x777, layer_shell.LAYER_OVERLAY)
    all_anchors = 1 | 2 | 4 | 8
    fns["set_anchors"].assert_called_once_with(0x777, all_anchors)
    fns["set_zone"].assert_called_once_with(0x777, -1)
    fns["set_kb"].assert_called_once_with(0x777, 2)
    fns["set_size"].assert_called_once()


def test_apply_overlay_lib_none_returns_false(monkeypatch, clean_lib_state):
    monkeypatch.setattr(layer_shell, "_get_lib", lambda: None)
    assert layer_shell.apply_overlay(object()) is False


def test_apply_overlay_get_returns_null(monkeypatch, clean_lib_state, caplog):
    fns = _mock_fns()
    fns["get"].return_value = 0
    _patch_apply_backend(monkeypatch, fns)

    with caplog.at_level("WARNING"):
        ok = layer_shell.apply_overlay(object())

    assert ok is False
    assert "returned null" in caplog.text


# ---------------------------------------------------------------------------
# 9. layer_shell_active flag lifecycle
# ---------------------------------------------------------------------------


def test_layer_shell_active_flag_set_only_on_success(monkeypatch, clean_lib_state):
    # failing call first
    monkeypatch.setattr(layer_shell, "_get_lib", lambda: None)
    assert layer_shell.apply_layer_shell(object(), "bottom", 10, (0, 50)) is False
    assert layer_shell.layer_shell_active() is False

    # then a successful one
    fns = _mock_fns()
    _patch_apply_backend(monkeypatch, fns)
    assert layer_shell.apply_layer_shell(object(), "bottom", 10, (0, 50)) is True
    assert layer_shell.layer_shell_active() is True


# ---------------------------------------------------------------------------
# 10. test_symbol_lookup: resolution via fully mocked ctypes (Task 4.2.6)
#    No real layer-shell-qt installation is required.
# ---------------------------------------------------------------------------


def _mocked_ctypes_lib(monkeypatch, symbol_table, lib_handle):
    """Patch ctypes so the real ``_resolve`` runs against a fake dlsym.

    ``_resolve`` calls ``ctypes.CDLL(None)`` to obtain the libc handle and
    then ``libc.dlsym(handle, name)`` twice: once with the library's handle
    and once with NULL (global namespace). The mock answers from
    *symbol_table*, a dict keyed by (handle_int, mangled_name), returning 0
    for unknown entries (dlsym's failure convention).

    Returns a mock library handle with ``_handle`` set.
    """
    mock_libc = MagicMock()
    mock_libc.dlsym.side_effect = lambda handle, name: symbol_table.get(
        (int(handle.value or 0), name), 0
    )

    def fake_cdll(name):
        if name is None:
            return mock_libc
        raise OSError(f"unexpected CDLL({name!r}) in mock")

    monkeypatch.setattr(layer_shell.ctypes, "CDLL", fake_cdll)

    lib = MagicMock()
    lib._handle = lib_handle
    return lib


def test_symbol_lookup(monkeypatch, caplog):
    """Symbol lookup helper: success, variant fallback, graceful failure.

    **Validates: Requirements 8** (symbol lookup across mangled-name
    variants with graceful fallback when none resolve).
    """
    primary = layer_shell._SYM_SET_ANCHORS[0]  # QFlags<Anchor> encoding
    fallback = layer_shell._SYM_SET_ANCHORS[1]  # plain-int encoding
    names = layer_shell._SYM_SET_ANCHORS

    # --- 1. symbol exists in the mocked library: first variant returned ---
    lib = _mocked_ctypes_lib(monkeypatch, {(0x2000, primary): 0x5001}, 0x2000)
    ptr = layer_shell._find_layer_shell_symbol(lib, names, "Window::setAnchors")
    assert ptr == 0x5001

    # --- 2. first variant missing, second found (version compat fallback) ---
    monkeypatch.undo()
    lib = _mocked_ctypes_lib(monkeypatch, {(0x2100, fallback): 0x5002}, 0x2100)
    ptr = layer_shell._find_layer_shell_symbol(lib, names, "Window::setAnchors")
    assert ptr == 0x5002

    # --- 3. no variant resolvable: returns None and logs a warning ---
    monkeypatch.undo()
    lib = _mocked_ctypes_lib(monkeypatch, {}, 0x2200)
    with caplog.at_level("WARNING"):
        ptr = layer_shell._find_layer_shell_symbol(lib, names, "Window::setAnchors")
    assert ptr is None
    assert "Window::setAnchors" in caplog.text
    assert "not found" in caplog.text
    # every candidate variant is named in the diagnostic
    assert primary.decode() in caplog.text
    assert fallback.decode() in caplog.text


def test_symbol_lookup_global_namespace_fallback(monkeypatch):
    """A symbol visible only in the global namespace (NULL handle) resolves."""
    primary = layer_shell._SYM_GET[0]
    # entry keyed with handle 0 = dlsym(NULL, name) hit
    lib = _mocked_ctypes_lib(monkeypatch, {(0, primary): 0x6001}, 0x2000)

    ptr = layer_shell._find_layer_shell_symbol(lib, [primary], "Window::get")
    assert ptr == 0x6001


# ---------------------------------------------------------------------------
# 11. test_fallback_behavior: graceful degradation (Task 4.2.7)
#    Requirement 8: symbol lookup falls back gracefully across
#    layer-shell-qt versions; callers run in normal window mode.
# ---------------------------------------------------------------------------


def _mock_cfunctype(monkeypatch):
    """Replace ctypes.CFUNCTYPE so wrapped pointers are inert MagicMocks.

    The real CFUNCTYPE would create callable pointers at fake addresses;
    invoking those segfaults. Tests that need the real _resolve/_find
    path but never actually call into the library use this.
    """

    def fake_ctype(*params):
        def wrap(ptr):
            m = MagicMock(name=f"fn@{hex(ptr or 0)}")
            m.return_value = 0x777
            return m

        return wrap

    monkeypatch.setattr(layer_shell.ctypes, "CFUNCTYPE", fake_ctype)


def _full_symbol_table(with_qflags_anchors=True):
    """Symbol table covering every _SYMBOL_SPECS entry.

    setAnchors resolves via the int-encoded variant only when
    *with_qflags_anchors* is False (version compatibility fallback).
    """
    table = {}
    for key in ("get", "set_layer", "set_zone", "set_size", "set_kb"):
        names, _, _ = layer_shell._SYMBOL_SPECS[key]
        for i, n in enumerate(names):
            table[n] = 0x2000 + i
    anchor_names = layer_shell._SYM_SET_ANCHORS
    if with_qflags_anchors:
        table[anchor_names[0]] = 0x2000
    else:
        table[anchor_names[1]] = 0x2001  # only int-encoded variant exists
    return table


def test_fallback_behavior_library_load_failure(monkeypatch, clean_lib_state, caplog):
    """No soname loadable: fallback log, False returns, no crash.

    **Validates: Requirements 8** (graceful fallback when the layer-shell
    library cannot be loaded at all).
    """

    def fail_cdll(name):
        raise OSError(f"cannot open {name!r}")

    monkeypatch.setattr(layer_shell.ctypes, "CDLL", fail_cdll)

    with caplog.at_level("WARNING"):
        lib = layer_shell._get_lib()
        ok = layer_shell.apply_layer_shell(object(), "bottom", 10, (0, 50))
        overlay_ok = layer_shell.apply_overlay(object())

    assert lib is None
    assert layer_shell._lib_rejected is True
    assert ok is False
    assert overlay_ok is False
    assert layer_shell.layer_shell_active() is False
    assert "library could not be loaded" in caplog.text
    assert "fallback" in caplog.text
    assert "last loader error" in caplog.text


def test_fallback_behavior_required_symbols_missing(
    monkeypatch, clean_lib_state, caplog
):
    """Library loads and version is fine, but required symbols are absent.

    **Validates: Requirements 8** (consolidated lookup reports every
    missing symbol and degrades to normal window mode).
    """
    monkeypatch.setattr(
        layer_shell.ctypes, "CDLL", _mock_cdll({"libLayerShellQtInterface.so.6"})
    )
    # only Window::get resolves; setAnchors/setLayer/setExclusiveZone do not
    monkeypatch.setattr(
        layer_shell, "_resolve", _stub_resolve({layer_shell._SYM_GET[0]: 0x1})
    )
    _mock_cfunctype(monkeypatch)
    _patch_apply_backend_sip(monkeypatch)

    with caplog.at_level("WARNING"):
        lib = layer_shell._get_lib()
        assert lib is not None  # Qt6 soname + get symbol → supported
        ok = layer_shell.apply_layer_shell(object(), "bottom", 10, (0, 50))

    assert ok is False
    assert layer_shell.layer_shell_active() is False
    assert "ould not resolve required" in caplog.text
    # every missing required symbol is named in the aggregated diagnostic
    assert "Window::setAnchors" in caplog.text
    assert "Window::setLayer" in caplog.text
    assert "Window::setExclusiveZone" in caplog.text
    assert "normal (X11-style) window mode" in caplog.text


def test_fallback_behavior_version_compat_int_abi(monkeypatch, clean_lib_state):
    """Unversioned build with only the int-encoded setAnchors still works.

    **Validates: Requirements 8** (multiple symbol variants / version
    compatibility: the second mangled variant resolves and layer-shell
    applies successfully).
    """
    monkeypatch.setattr(
        layer_shell.ctypes, "CDLL", _mock_cdll({"libLayerShellQtInterface.so"})
    )
    table = _full_symbol_table(with_qflags_anchors=False)
    monkeypatch.setattr(layer_shell, "_resolve", _stub_resolve(table))
    _mock_cfunctype(monkeypatch)
    _patch_apply_backend_sip(monkeypatch)

    lib = layer_shell._get_lib()
    assert lib is not None

    info = layer_shell.detect_layer_shell_version(lib)
    assert info["qt_major"] == 6  # inferred from the int-encoded overload
    assert info["abi"] == "int"
    assert info["supported"] is True

    ok = layer_shell.apply_layer_shell(object(), "bottom", 42, (0, 60))
    assert ok is True
    assert layer_shell.layer_shell_active() is True


def _patch_apply_backend_sip(monkeypatch, win_ptr=0x1234):
    """Stub PyQt6.sip so apply_* can 'unwrap' any object."""

    class _Sip:
        @staticmethod
        def unwrapinstance(obj):
            return win_ptr

    import sys

    monkeypatch.setitem(sys.modules, "PyQt6.sip", _Sip)
    import PyQt6

    monkeypatch.setattr(PyQt6, "sip", _Sip, raising=False)


def test_fallback_behavior_qt5_lib_rejected(monkeypatch, clean_lib_state, caplog):
    """A Qt5-linked build is detected via soname and rejected gracefully.

    **Validates: Requirements 8** (version change detected gracefully,
    fallback to normal window mode).
    """
    monkeypatch.setattr(
        layer_shell.ctypes, "CDLL", _mock_cdll({"libLayerShellQtInterface.so.5"})
    )
    monkeypatch.setattr(
        layer_shell,
        "_resolve",
        _stub_resolve(_full_symbol_table(with_qflags_anchors=True)),
    )

    with caplog.at_level("WARNING"):
        lib = layer_shell._get_lib()
        ok = layer_shell.apply_layer_shell(object(), "bottom", 10, (0, 50))

    assert lib is None
    assert layer_shell._lib_rejected is True
    assert ok is False
    assert layer_shell.layer_shell_active() is False
    assert "not supported" in caplog.text
    assert layer_shell._version_info["qt_major"] == 5


# --- position_dock fallback (callers handle layer-shell absence) -----------


def _position_dock_stub(layer_shell_active, is_wayland=True):
    """Minimal stand-in driving the *real* DockWindow.position_dock."""
    from PyQt6.QtCore import QRect

    class _Screen:
        def geometry(self):
            return QRect(0, 0, 1920, 1080)

    class _DockBar:
        def __init__(self):
            self.setGeometry = MagicMock()
            self.panel_y_offset = 0
            self.refresh_layout = MagicMock()

    class _Stub:
        pass

    stub = _Stub()
    stub.layer_shell_active = layer_shell_active
    stub.is_wayland = is_wayland
    stub.screen = lambda: _Screen()
    stub.windowHandle = lambda: None
    stub.config = MagicMock()
    stub.resize = MagicMock()
    stub.setGeometry = MagicMock()
    stub.update_input_region = MagicMock()
    stub._ls_sync_auto_hide = MagicMock()
    stub._set_strut = MagicMock()
    stub._dock_sizes = lambda: (60, 20, 80)
    stub.dock_bar = _DockBar()
    return stub


def _run_position_dock(stub):
    from linxdock.dock_window import DockWindow

    DockWindow.position_dock(stub)


def test_fallback_position_dock_wayland_normal_window_mode(caplog):
    """Layer-shell unavailable on Wayland: X11-style geometry, no crash.

    **Validates: Requirements 8** (callers fall back gracefully when the
    layer-shell path is not taken).
    """
    stub = _position_dock_stub(layer_shell_active=False, is_wayland=True)

    with caplog.at_level("INFO"):
        _run_position_dock(stub)  # must not raise

    # X11-style fallback: window pinned to the bottom of the screen
    stub.setGeometry.assert_called_once_with(0, 1080 - 80, 1920, 80)
    stub._set_strut.assert_not_called()  # no strut on Wayland fallback
    stub.dock_bar.refresh_layout.assert_called_once()
    assert "without layer-shell" in caplog.text
    assert "normal window mode" in caplog.text


def test_fallback_position_dock_x11_sets_strut(caplog):
    """On X11 the fallback additionally reserves space via _NET_WM_STRUT."""
    stub = _position_dock_stub(layer_shell_active=False, is_wayland=False)

    with caplog.at_level("INFO"):
        _run_position_dock(stub)

    stub.setGeometry.assert_called_once_with(0, 1080 - 80, 1920, 80)
    stub._set_strut.assert_called_once_with(60, stub.screen().geometry())


def test_fallback_position_dock_layer_shell_active_no_geometry(caplog):
    """With layer-shell active, the compositor owns x/y (resize only)."""
    stub = _position_dock_stub(layer_shell_active=True, is_wayland=True)

    with caplog.at_level("INFO"):
        _run_position_dock(stub)

    stub.resize.assert_called_once_with(1920, 80)
    stub.setGeometry.assert_not_called()
    stub.update_input_region.assert_called_once()
    assert "layer-shell active" in caplog.text
