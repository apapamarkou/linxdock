"""Tests for icon_theme module."""

from linxdock.icon_theme import get_fallback_icon, get_icon


def test_get_fallback_icon():
    """Test fallback icon is not null."""
    icon = get_fallback_icon()
    assert icon is not None


def test_get_known_icon():
    """Test getting a known icon name."""
    # Test with a generic icon that should exist
    icon = get_icon("application-x-executable")
    # May be null if theme not set up, but function should not crash
    assert icon is not None


def test_get_icon_with_size():
    """Test getting icon with specific size."""
    icon = get_icon("application-x-executable", 64)
    assert icon is not None


def test_get_nonexistent_icon():
    """Test getting non-existent icon falls back."""
    icon = get_icon("this-icon-does-not-exist-12345")
    # Should return fallback, not null
    assert icon is not None
