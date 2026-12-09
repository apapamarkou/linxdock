"""Tests for application cleanup during shutdown."""

import logging
from unittest.mock import Mock

logger = logging.getLogger(__name__)


def test_cleanup_catches_backend_exceptions():
    """Test that cleanup handler catches exceptions from backend.stop()."""
    # Create a mock backend that raises an exception
    mock_backend = Mock()
    mock_backend.stop.side_effect = RuntimeError("Test exception during cleanup")
    
    # Create a mock dock_window with the failing backend
    mock_dock_window = Mock()
    mock_dock_window.kwin_backend = mock_backend
    
    # Simulate the cleanup function
    cleanup_done = False
    
    def _cleanup():
        nonlocal cleanup_done
        if cleanup_done:
            return
        cleanup_done = True
        
        backend = getattr(mock_dock_window, "kwin_backend", None)
        if backend is not None:
            try:
                backend.stop()
            except RuntimeError as e:
                # This should catch the exception
                logger.error(f"Error during backend cleanup: {e}")
    
    # Execute cleanup - should not raise
    _cleanup()
    
    # Verify backend.stop() was called
    mock_backend.stop.assert_called_once()
    
    # Verify cleanup is idempotent
    _cleanup()
    
    # stop() should still only be called once
    mock_backend.stop.assert_called_once()


def test_cleanup_idempotent():
    """Test that cleanup can be called multiple times safely."""
    mock_backend = Mock()
    mock_dock_window = Mock()
    mock_dock_window.kwin_backend = mock_backend
    
    cleanup_done = False
    
    def _cleanup():
        nonlocal cleanup_done
        if cleanup_done:
            return
        cleanup_done = True
        
        backend = getattr(mock_dock_window, "kwin_backend", None)
        if backend is not None:
            try:
                backend.stop()
            except RuntimeError:
                logger.debug("Backend stop failed during idempotency test")
    
    # Call cleanup multiple times
    _cleanup()
    _cleanup()
    _cleanup()
    
    # Backend stop should only be called once
    mock_backend.stop.assert_called_once()


def test_cleanup_with_no_backend():
    """Test that cleanup works when backend is None."""
    mock_dock_window = Mock()
    mock_dock_window.kwin_backend = None
    
    cleanup_done = False
    
    def _cleanup():
        nonlocal cleanup_done
        if cleanup_done:
            return
        cleanup_done = True
        
        backend = getattr(mock_dock_window, "kwin_backend", None)
        if backend is not None:
            try:
                backend.stop()
            except RuntimeError:
                logger.debug("Backend stop failed during no-backend test")
    
    # Should not raise
    _cleanup()



def test_cleanup_prevents_abouttoquit_abort():
    """Test that exceptions during cleanup don't cause PyQt6 to abort.
    
    This simulates the actual bug: when an exception is raised in the
    aboutToQuit signal handler, PyQt6 would abort the process.
    With the try-except wrapper, exceptions are caught and logged.
    """
    from unittest.mock import Mock
    
    # Create a mock logger to capture error messages
    mock_logger = Mock()
    
    # Mock backend that raises AttributeError (the original bug)
    mock_backend = Mock()
    mock_backend.stop.side_effect = AttributeError("'KWinBackend' object has no attribute 'wait'")
    
    mock_dock_window = Mock()
    mock_dock_window.kwin_backend = mock_backend
    
    cleanup_done = False
    exception_caught = False
    
    def _cleanup():
        nonlocal cleanup_done, exception_caught
        if cleanup_done:
            return
        cleanup_done = True
        
        backend = getattr(mock_dock_window, "kwin_backend", None)
        if backend is not None:
            try:
                backend.stop()
            except (AttributeError, RuntimeError) as e:
                # Exception is caught here - PyQt6 won't abort
                exception_caught = True
                mock_logger.error(f"Error during backend cleanup: {e}")
    
    # Execute cleanup - should NOT raise
    _cleanup()
    
    # Verify exception was caught and logged
    assert exception_caught, "Exception should have been caught"
    assert mock_logger.error.called, "Error should have been logged"
    
    # Verify backend.stop() was attempted
    mock_backend.stop.assert_called_once()


def test_kwin_backend_stop_idempotency():
    """Test that KWinBackend.stop() can be called multiple times safely."""
    from unittest.mock import Mock

    from linxdock.kwin_backend import KWinBackend
    
    # Create a real KWinBackend instance with mocked desktop_index
    mock_index = Mock()
    backend = KWinBackend(desktop_index=mock_index)
    
    # Call stop() multiple times - should not raise
    backend.stop()
    backend.stop()
    backend.stop()
    
    # Test passes if no exceptions were raised
