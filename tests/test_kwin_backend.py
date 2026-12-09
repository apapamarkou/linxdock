"""Tests for KWinBackend."""

from unittest.mock import Mock, patch


def test_kwin_backend_no_wait_method():
    """Verify KWinBackend doesn't have wait() method.
    
    This test prevents regression of the shutdown crash bug where
    main.py incorrectly called kwin_backend.wait(1000).
    KWinBackend is a QObject, not a QThread, and has no wait() method.
    """
    from linxdock.kwin_backend import KWinBackend
    
    # Mock the desktop_index parameter to avoid dependencies
    mock_desktop_index = Mock()
    
    # Create a KWinBackend instance
    backend = KWinBackend(desktop_index=mock_desktop_index)
    
    # Verify it does not have a wait() method
    assert not hasattr(backend, 'wait'), \
        "KWinBackend should not have a wait() method (it's a QObject, not a QThread)"
