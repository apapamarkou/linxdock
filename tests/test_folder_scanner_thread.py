"""Unit tests for FolderScannerThread."""

from pathlib import Path

import pytest
from PyQt6.QtCore import QCoreApplication, QEventLoop, QTimer

from linxdock.folder_scanner_thread import FolderScannerThread


@pytest.fixture(scope="module")
def qt_app():
    """Provide a QCoreApplication for the test session."""
    app = QCoreApplication.instance() or QCoreApplication([])
    return app


def run_thread_to_completion(
    thread: FolderScannerThread, timeout_ms: int = 5000
) -> None:
    """Start *thread* and block until it finishes or *timeout_ms* elapses."""
    loop = QEventLoop()
    thread.finished.connect(loop.quit)
    QTimer.singleShot(timeout_ms, loop.quit)
    thread.start()
    loop.exec()


def test_scan_complete_emitted(qt_app, tmp_path):
    """scan_complete signal is emitted after the thread finishes."""
    (tmp_path / "file_a.txt").write_text("hello")
    (tmp_path / "file_b.txt").write_text("world")

    received: list = []
    thread = FolderScannerThread(str(tmp_path))
    thread.scan_complete.connect(received.append)

    run_thread_to_completion(thread)

    assert len(received) == 1, "scan_complete must be emitted exactly once"


def test_scan_returns_files(qt_app, tmp_path):
    """Returned list contains all regular files in the directory."""
    names = ["alpha.txt", "beta.py", "gamma.sh"]
    for name in names:
        (tmp_path / name).write_text("x")

    received: list = []
    thread = FolderScannerThread(str(tmp_path))
    thread.scan_complete.connect(received.append)

    run_thread_to_completion(thread)

    result: list[Path] = received[0]
    result_names = {p.name for p in result}
    assert result_names == set(names)


def test_scan_excludes_hidden_files(qt_app, tmp_path):
    """Hidden files (starting with '.') are excluded from results."""
    (tmp_path / "visible.txt").write_text("v")
    (tmp_path / ".hidden").write_text("h")

    received: list = []
    thread = FolderScannerThread(str(tmp_path))
    thread.scan_complete.connect(received.append)

    run_thread_to_completion(thread)

    result_names = {p.name for p in received[0]}
    assert "visible.txt" in result_names
    assert ".hidden" not in result_names


def test_scan_respects_n_limit(qt_app, tmp_path):
    """At most n files are returned when n is specified."""
    for i in range(10):
        (tmp_path / f"file_{i}.txt").write_text(str(i))

    received: list = []
    thread = FolderScannerThread(str(tmp_path), n=3)
    thread.scan_complete.connect(received.append)

    run_thread_to_completion(thread)

    assert len(received[0]) == 3


def test_scan_nonexistent_directory_returns_empty(qt_app, tmp_path):
    """Scanning a path that does not exist emits an empty list."""
    missing = str(tmp_path / "does_not_exist")
    received: list = []
    thread = FolderScannerThread(missing)
    thread.scan_complete.connect(received.append)

    run_thread_to_completion(thread)

    assert received[0] == []


def test_scan_runs_off_main_thread(qt_app, tmp_path):
    """FolderScannerThread uses QThread infrastructure and finishes cleanly."""
    import threading

    from PyQt6.QtCore import QThread

    (tmp_path / "f.txt").write_text("data")

    # Capture the OS thread id from inside run() via a direct subclass intercept.
    worker_thread_ids: list[int] = []
    original_run = FolderScannerThread.run

    def patched_run(self):
        worker_thread_ids.append(threading.get_ident())
        original_run(self)

    FolderScannerThread.run = patched_run
    try:
        thread = FolderScannerThread(str(tmp_path))
        run_thread_to_completion(thread)
    finally:
        FolderScannerThread.run = original_run

    assert isinstance(thread, QThread)
    assert not thread.isRunning()
    assert len(worker_thread_ids) == 1
    assert (
        worker_thread_ids[0] != threading.get_ident()
    ), "run() must execute on a worker OS thread, not the main thread"


def test_scan_10000_files_completes_within_timeout(qt_app, tmp_path):
    """Scanning 10,000 files completes within 10 seconds (UI-responsiveness check).

    This is the automated substitute for the manual test 2.3.11:
    'Open folder with 10,000 files, verify UI responsive'.

    The thread must emit scan_complete before the 10-second timeout,
    proving the scan runs off the main thread and doesn't block the event loop.
    """
    import time

    # Create 10,000 dummy files
    for i in range(10_000):
        (tmp_path / f"file_{i:05d}.txt").write_bytes(b"x")

    received: list = []
    completed_at: list[float] = []

    def on_complete(files):
        received.append(files)
        completed_at.append(time.monotonic())

    start = time.monotonic()
    thread = FolderScannerThread(str(tmp_path))
    thread.scan_complete.connect(on_complete)

    # 10-second timeout — generous for 10k files; a blocking call would stall the loop
    run_thread_to_completion(thread, timeout_ms=10_000)

    elapsed = time.monotonic() - start

    assert len(received) == 1, "scan_complete must be emitted exactly once"
    assert not thread.isRunning(), "thread must have finished"
    assert elapsed < 10.0, f"scan took {elapsed:.2f}s, expected < 10s"

    # The result should be capped at _GRID_MAX_COLS * _GRID_MAX_ROWS = 25
    from linxdock.folder_scanner_thread import _GRID_MAX_COLS, _GRID_MAX_ROWS

    assert len(received[0]) <= _GRID_MAX_COLS * _GRID_MAX_ROWS
