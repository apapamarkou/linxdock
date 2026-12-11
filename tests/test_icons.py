"""Well-formedness tests for bundled SVG icons."""

import xml.etree.ElementTree as ET
from pathlib import Path

ICONS_DIR = Path(__file__).parent.parent / "src" / "linxdock" / "icons"


def test_linxdock_svg_is_well_formed():
    """linxdock.svg must be parseable as valid XML."""
    svg_path = ICONS_DIR / "linxdock.svg"
    assert svg_path.exists(), f"Icon not found: {svg_path}"
    ET.parse(svg_path)  # raises ParseError if not well-formed


def test_linxdock_preferences_svg_is_well_formed():
    """linxdock-preferences.svg must be parseable as valid XML."""
    svg_path = ICONS_DIR / "linxdock-preferences.svg"
    assert svg_path.exists(), f"Icon not found: {svg_path}"
    ET.parse(svg_path)  # raises ParseError if not well-formed
