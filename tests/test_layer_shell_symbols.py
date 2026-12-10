"""Unit tests for _find_layer_shell_symbol helper (Task 3.2.1)."""

import pytest

from linxdock import layer_shell


class _FakeLib:
    _handle = 0xDEAD


def _patch_resolve(monkeypatch, found: dict):
    def fake_resolve(lib, mangled):
        return found.get(mangled)

    monkeypatch.setattr(layer_shell, "_resolve", fake_resolve)


def test_first_matching_variant_returned(monkeypatch):
    good = b"_ZN12LayerShellQt6Window3getEP7QWindow"
    _patch_resolve(monkeypatch, {good: 0x1234})
    ptr = layer_shell._find_layer_shell_symbol(
        _FakeLib(), [b"bogus1", good, b"bogus2"], "Window::get"
    )
    assert ptr == 0x1234


def test_first_candidate_tried_first(monkeypatch):
    a, b = b"symA", b"symB"
    _patch_resolve(monkeypatch, {a: 0x1, b: 0x2})
    assert layer_shell._find_layer_shell_symbol(_FakeLib(), [a, b]) == 0x1
    assert layer_shell._find_layer_shell_symbol(_FakeLib(), [b, a]) == 0x2


def test_none_when_no_variant_found(monkeypatch, caplog):
    _patch_resolve(monkeypatch, {})
    with caplog.at_level("WARNING"):
        ptr = layer_shell._find_layer_shell_symbol(
            _FakeLib(), [b"nope1", b"nope2"], "Window::setLayer"
        )
    assert ptr is None
    assert "Window::setLayer" in caplog.text
    assert "nope1" in caplog.text and "nope2" in caplog.text


def test_description_defaults_to_first_name(monkeypatch, caplog):
    _patch_resolve(monkeypatch, {})
    with caplog.at_level("WARNING"):
        layer_shell._find_layer_shell_symbol(_FakeLib(), [b"_ZNbad"])
    assert "_ZNbad" in caplog.text


def test_load_functions_returns_none_when_required_missing(monkeypatch, caplog):
    _patch_resolve(monkeypatch, {})
    with caplog.at_level("WARNING"):
        fns = layer_shell._load_functions(
            _FakeLib(),
            ("get", "set_anchors"),
            fail_msg="required missing",
        )
    assert fns is None
    assert "required missing" in caplog.text


def test_load_functions_required_resolved(monkeypatch):
    get_name = layer_shell._SYMBOL_SPECS["get"][0][0]
    _patch_resolve(monkeypatch, {get_name: 0x1234})
    fns = layer_shell._load_functions(_FakeLib(), ("get",))
    assert fns is not None
    assert callable(fns["get"])


def test_load_functions_optional_missing_becomes_none(monkeypatch):
    get_name = layer_shell._SYMBOL_SPECS["get"][0][0]
    _patch_resolve(monkeypatch, {get_name: 0x1234})
    fns = layer_shell._load_functions(
        _FakeLib(), ("get",), optional=("set_size", "set_kb")
    )
    assert fns is not None
    assert fns["set_size"] is None
    assert fns["set_kb"] is None


# --- Task 3.2.3: multiple symbol name variants ---


def test_mangled_names_primary_encoding_preserved():
    """Primary variants must match the encodings shipped by layer-shell-qt 6."""
    assert layer_shell._SYM_GET == [b"_ZN12LayerShellQt6Window3getEP7QWindow"]
    assert (
        layer_shell._SYM_SET_ANCHORS[0]
        == b"_ZN12LayerShellQt6Window10setAnchorsE6QFlagsINS0_6AnchorEE"
    )
    assert (
        layer_shell._SYM_SET_LAYER[0]
        == b"_ZN12LayerShellQt6Window8setLayerENS0_5LayerE"
    )
    assert (
        layer_shell._SYM_SET_ZONE[0]
        == b"_ZN12LayerShellQt6Window16setExclusiveZoneEi"
    )
    assert (
        layer_shell._SYM_SET_SIZE[0]
        == b"_ZN12LayerShellQt6Window14setDesiredSizeERK5QSize"
    )
    assert (
        layer_shell._SYM_SET_KB[0]
        == b"_ZN12LayerShellQt6Window24setKeyboardInteractivityENS0_21KeyboardInteractivityE"
    )


def test_int_encoding_fallback_variants_present():
    """Newer Qt6-style builds pass enums as plain ints; those variants must exist."""
    assert b"_ZN12LayerShellQt6Window10setAnchorsEi" in layer_shell._SYM_SET_ANCHORS
    assert b"_ZN12LayerShellQt6Window8setLayerEi" in layer_shell._SYM_SET_LAYER
    assert (
        b"_ZN12LayerShellQt6Window24setKeyboardInteractivityEi"
        in layer_shell._SYM_SET_KB
    )
    assert b"_ZN12LayerShellQt6Window14setDesiredSizeE5QSize" in layer_shell._SYM_SET_SIZE


def test_load_functions_resolves_fallback_variant(monkeypatch):
    """When the primary encoding is missing, the int-encoded variant must work."""
    fallback = b"_ZN12LayerShellQt6Window10setAnchorsEi"
    assert fallback in layer_shell._SYM_SET_ANCHORS
    _patch_resolve(monkeypatch, {fallback: 0x42})
    fns = layer_shell._load_functions(
        _FakeLib(),
        ("set_anchors",),
    )
    assert fns is not None
    assert callable(fns["set_anchors"])


def test_mangled_names_all_share_namespace_prefix():
    """Every generated candidate targets LayerShellQt::Window."""
    for names in (
        layer_shell._SYM_GET,
        layer_shell._SYM_SET_ANCHORS,
        layer_shell._SYM_SET_LAYER,
        layer_shell._SYM_SET_ZONE,
        layer_shell._SYM_SET_SIZE,
        layer_shell._SYM_SET_KB,
    ):
        assert names, "variants must not be empty"
        for n in names:
            assert n.startswith(layer_shell._NS_CLASS_PREFIX)


# --- Task 3.2.4: layer-shell-qt version detection ---


class _FakeCDLLLib:
    _handle = 0xBEEF


@pytest.fixture
def reset_lib_state():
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


def _make_cdll(monkeypatch, available):
    """Patch ctypes.CDLL so only sonames in `available` load; others raise."""

    def fake_cdll(name):
        if name in available:
            return _FakeCDLLLib()
        raise OSError(f"cannot open {name}")

    monkeypatch.setattr(layer_shell.ctypes, "CDLL", fake_cdll)


_QFLAGS_NAME = layer_shell._SYM_SET_ANCHORS[0]
_INT_NAME = layer_shell._SYM_SET_ANCHORS[1]
_GET_NAME = layer_shell._SYM_GET[0]


def _patch_resolve_by_name(monkeypatch, found):
    def fake_resolve(lib, mangled):
        return found.get(mangled)

    monkeypatch.setattr(layer_shell, "_resolve", fake_resolve)


def test_detect_qt6_qflags_supported(monkeypatch, reset_lib_state, caplog):
    _make_cdll(monkeypatch, {"libLayerShellQtInterface.so.6"})
    _patch_resolve_by_name(monkeypatch, {_QFLAGS_NAME: 0x1, _GET_NAME: 0x2})
    with caplog.at_level("INFO"):
        lib = layer_shell._get_lib()
    assert lib is not None
    info = layer_shell.detect_layer_shell_version(lib)
    assert info["qt_major"] == 6
    assert info["abi"] == "qflags"
    assert info["supported"] is True
    assert "version detected" in caplog.text
    assert layer_shell._lib_rejected is False


def test_detect_qt6_int_abi_supported(monkeypatch, reset_lib_state):
    _make_cdll(monkeypatch, {"libLayerShellQtInterface.so.6"})
    _patch_resolve_by_name(monkeypatch, {_INT_NAME: 0x3, _GET_NAME: 0x2})
    lib = layer_shell._get_lib()
    info = layer_shell.detect_layer_shell_version(lib)
    assert info["abi"] == "int"
    assert info["supported"] is True


def test_qt5_lib_rejected_falls_back(monkeypatch, reset_lib_state, caplog):
    """Only the Qt5 soname exists: version detection must reject it and
    _get_lib must return None so callers fall back to normal window mode."""
    _make_cdll(
        monkeypatch,
        {"libLayerShellQtInterface.so.5"},
    )
    _patch_resolve_by_name(monkeypatch, {_QFLAGS_NAME: 0x1, _GET_NAME: 0x2})
    with caplog.at_level("WARNING"):
        lib = layer_shell._get_lib()
    assert lib is None
    assert layer_shell._lib_rejected is True
    assert "not supported" in caplog.text
    assert "window mode" in caplog.text
    # cached info still reports the detected (Qt5) version
    assert layer_shell._version_info["qt_major"] == 5
    assert layer_shell._version_info["supported"] is False
    # subsequent calls stay in fallback
    assert layer_shell._get_lib() is None


def test_unversioned_with_int_abi_treated_as_qt6(monkeypatch, reset_lib_state):
    _make_cdll(monkeypatch, {"libLayerShellQtInterface.so"})
    _patch_resolve_by_name(monkeypatch, {_INT_NAME: 0x3, _GET_NAME: 0x2})
    lib = layer_shell._get_lib()
    assert lib is not None
    info = layer_shell.detect_layer_shell_version(lib)
    assert info["qt_major"] == 6
    assert info["supported"] is True


def test_unversioned_qflags_only_assumed_supported(monkeypatch, reset_lib_state):
    _make_cdll(monkeypatch, {"libLayerShellQtInterface.so"})
    _patch_resolve_by_name(monkeypatch, {_QFLAGS_NAME: 0x1, _GET_NAME: 0x2})
    lib = layer_shell._get_lib()
    assert lib is not None  # qflags ABI is used by current Qt6 builds too
    info = layer_shell.detect_layer_shell_version(lib)
    assert info["abi"] == "qflags"
    assert info["supported"] is True


def test_missing_symbols_unsupported(monkeypatch, reset_lib_state, caplog):
    """A loaded lib whose symbol set is empty is rejected at load time and
    callers fall back to normal window mode."""
    _make_cdll(monkeypatch, {"libLayerShellQtInterface.so.6"})
    _patch_resolve_by_name(monkeypatch, {})
    with caplog.at_level("WARNING"):
        lib = layer_shell._get_lib()
    assert lib is None
    assert layer_shell._lib_rejected is True
    assert layer_shell._version_info["supported"] is False


def test_detection_result_is_cached(monkeypatch, reset_lib_state):
    _make_cdll(monkeypatch, {"libLayerShellQtInterface.so.6"})
    calls = []

    def fake_resolve(lib, mangled):
        calls.append(mangled)
        return 0x1 if mangled == _QFLAGS_NAME or mangled == _GET_NAME else None

    monkeypatch.setattr(layer_shell, "_resolve", fake_resolve)
    lib = layer_shell._get_lib()
    layer_shell.detect_layer_shell_version(lib)
    n = len(calls)
    again = layer_shell.detect_layer_shell_version(lib)
    assert len(calls) == n  # no re-probing
    assert again is layer_shell._version_info


def test_get_version_without_lib(monkeypatch, reset_lib_state):
    _make_cdll(monkeypatch, set())
    info = layer_shell.get_layer_shell_version()
    assert info["supported"] is False
    assert info["description"] == "not loaded"


# --- Task 3.2.5: fallback logging ---


def test_lib_load_failure_logs_diagnostics(monkeypatch, reset_lib_state, caplog):
    """When no library loads, the warning must name the probed sonames,
    the loader error, and the fallback path."""
    _make_cdll(monkeypatch, set())
    with caplog.at_level("WARNING"):
        lib = layer_shell._get_lib()
    assert lib is None
    assert layer_shell._lib_rejected is True
    for soname in layer_shell._SONAMES:
        assert soname in caplog.text
    assert "cannot open" in caplog.text  # loader error surfaced
    assert "fallback" in caplog.text.lower()
    assert "window mode" in caplog.text


def test_required_symbols_failure_names_missing_symbols(
    monkeypatch, reset_lib_state, caplog
):
    """The aggregated failure must list which symbols were missing, the
    loaded soname, and the fallback."""
    _make_cdll(monkeypatch, {"libLayerShellQtInterface.so.6"})
    _patch_resolve_by_name(monkeypatch, {_QFLAGS_NAME: 0x1, _GET_NAME: 0x2})
    lib = layer_shell._get_lib()
    assert lib is not None
    # only get/setAnchors symbols resolve; setLayer is missing
    with caplog.at_level("WARNING"):
        fns = layer_shell._load_functions(
            lib, ("get", "set_anchors", "set_layer")
        )
    assert fns is None
    assert "Window::setLayer" in caplog.text
    assert "libLayerShellQtInterface.so.6" in caplog.text
    assert "window mode" in caplog.text
    assert "fallback" in caplog.text.lower()


def test_symbol_not_found_log_lists_all_variants(monkeypatch, caplog):
    _patch_resolve(monkeypatch, {})
    with caplog.at_level("WARNING"):
        layer_shell._find_layer_shell_symbol(
            _FakeLib(), [b"varA", b"varB"], "Window::get"
        )
    assert "varA" in caplog.text and "varB" in caplog.text
