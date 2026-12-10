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
