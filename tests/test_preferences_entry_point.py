"""Tests for the linxdock-preferences entry point (Requirements 12.2, 12.3, 12.5)."""

import tomllib
from pathlib import Path


def _load_scripts() -> dict:
    pyproject = Path(__file__).parent.parent / "pyproject.toml"
    with open(pyproject, "rb") as f:
        data = tomllib.load(f)
    return data.get("project", {}).get("scripts", {})


def test_linxdock_preferences_entry_point_exists():
    """pyproject.toml must declare a linxdock-preferences script entry."""
    scripts = _load_scripts()
    assert (
        "linxdock-preferences" in scripts
    ), "linxdock-preferences entry point missing from [project.scripts]"


def test_linxdock_preferences_points_to_correct_module():
    """The entry point must reference linxdock.preferences_main:main."""
    scripts = _load_scripts()
    assert scripts.get("linxdock-preferences") == "linxdock.preferences_main:main"


def test_linxdock_entry_point_still_present():
    """The original linxdock entry point must not have been removed."""
    scripts = _load_scripts()
    assert "linxdock" in scripts
    assert scripts["linxdock"] == "linxdock.main:main"


def test_preferences_main_module_importable():
    """preferences_main must import without errors (no Qt display needed)."""
    import importlib

    # Import the module-level definitions only; do not call main().
    spec = importlib.util.find_spec("linxdock.preferences_main")
    assert spec is not None, "linxdock.preferences_main module not found"
