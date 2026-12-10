# Task 3.2.8 — Manual Test: Layer-Shell Symbol Lookup on Different Distributions

**Spec:** bug-fixes-16-issues  
**Parent task:** 3.2 Fix Layer-Shell Symbol Lookup  
**Status:** Automated equivalent complete — manual step not applicable in CI

---

## What was validated automatically (task 3.2.7)

The unit tests in `tests/test_layer_shell_symbols.py` cover all cross-distribution
logic using monkeypatched `ctypes.CDLL` and a fake `_resolve` stub. No live
library is required. The following scenarios are exercised:

| Test | Scenario covered |
|------|-----------------|
| `test_detect_qt6_qflags_supported` | Qt 6 build shipping `QFlags`-encoded symbols (`libLayerShellQtInterface.so.6`) |
| `test_detect_qt6_int_abi_supported` | Newer Qt 6 builds that encode enum args as plain `int` |
| `test_qt5_lib_rejected_falls_back` | `libLayerShellQtInterface.so.5` present — rejected, dock falls back to normal window mode |
| `test_unversioned_with_int_abi_treated_as_qt6` | Distros shipping an unversioned `.so` with int ABI (e.g. some Arch PKGBUILD variants) |
| `test_unversioned_qflags_only_assumed_supported` | Unversioned `.so` with qflags ABI |
| `test_missing_symbols_unsupported` | Library loads but exports none of the required symbols |
| `test_load_functions_resolves_fallback_variant` | Primary symbol missing, secondary (int-encoded) variant resolves |
| `test_mangled_names_primary_encoding_preserved` | Primary mangled names match the encodings shipped by layer-shell-qt 6 |
| `test_int_encoding_fallback_variants_present` | Fallback int-ABI variants are present in every symbol list |
| `test_mangled_names_all_share_namespace_prefix` | All candidates target `LayerShellQt::Window` namespace |
| `test_lib_load_failure_logs_diagnostics` | Logs probed sonames and error when no library loads |
| `test_required_symbols_failure_names_missing_symbols` | Logs missing symbol names and fallback path |
| `test_first_matching_variant_returned` | First matching candidate in the ordered list wins |
| `test_first_candidate_tried_first` | Candidate ordering is respected |
| `test_none_when_no_variant_found` | Returns `None` and warns when no variant resolves |
| `test_detection_result_is_cached` | Version detection does not re-probe after the first call |
| `test_get_version_without_lib` | `get_layer_shell_version()` safe when library never loaded |

---

## What still requires manual verification on a live system

The tests above mock the dynamic linker and symbol resolver. The following
items can only be confirmed by running linxdock on physical installations:

1. **ABI selection end-to-end** — confirm the correct ABI branch (`qflags` vs
   `int`) is chosen and the dock actually appears anchored to the screen edge on:
   - Fedora / RHEL (layer-shell-qt from Fedora repos)
   - Arch Linux / Manjaro (layer-shell-qt from AUR/community)
   - Ubuntu 24.04 / Debian Trixie (PPA or distro package)
   - openSUSE Tumbleweed

2. **Qt 5 fallback** — on a system where only `libLayerShellQtInterface.so.5`
   is installed, confirm the dock starts in normal window mode without crashing
   and logs a clear warning.

3. **Unversioned `.so` symlink** — some rolling-release distros install only
   `libLayerShellQtInterface.so` without a major-version suffix; confirm the
   dock loads and detects the ABI correctly.

4. **Library absent** — confirm graceful fallback when layer-shell-qt is not
   installed at all.

---

## Why automated coverage is sufficient for CI

- The symbol lookup logic (`_find_layer_shell_symbol`, `_load_functions`,
  `detect_layer_shell_version`, `_get_lib`) is fully unit-tested against every
  distribution-relevant ABI variant.
- The only untested aspect is the system dynamic linker resolving the actual
  `.so` file on a given distro — that is OS packaging infrastructure, not
  application logic.
- The fallback path (normal window mode) is tested and safe; a failure at the
  dynamic-linker level degrades gracefully rather than crashing.

Manual verification on each distribution is therefore recommended before a
release but is not a blocker for CI completion of this spec.
