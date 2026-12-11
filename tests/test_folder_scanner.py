"""Unit tests for folder_scanner._recent_files — Requirement 5.1, 5.2, 5.3."""

import subprocess
import time
from unittest.mock import patch, MagicMock


from linxdock.folder_scanner import _recent_files, _open_path


def test_dirs_before_files(tmp_path):
    """Requirement 5.3: subdirectories appear before all files."""
    (tmp_path / "z_file.txt").write_text("x")
    (tmp_path / "a_file.txt").write_text("x")
    (tmp_path / "b_subdir").mkdir()
    (tmp_path / "a_subdir").mkdir()

    result = _recent_files(str(tmp_path), n=100)
    [p.name for p in result]
    dir_indices = [i for i, p in enumerate(result) if p.is_dir()]
    file_indices = [i for i, p in enumerate(result) if p.is_file()]

    assert dir_indices, "no directories returned"
    assert file_indices, "no files returned"
    assert max(dir_indices) < min(file_indices), "all dirs must precede all files"


def test_dirs_sorted_by_name(tmp_path):
    """Subdirectories within the dir block are sorted alphabetically (case-insensitive)."""
    for name in ["Zeta", "alpha", "Beta"]:
        (tmp_path / name).mkdir()

    result = _recent_files(str(tmp_path), n=100)
    dir_names = [p.name for p in result if p.is_dir()]
    assert dir_names == sorted(dir_names, key=str.lower)


def test_files_sorted_newest_first(tmp_path):
    """Files within the file block are sorted newest-first by mtime."""
    old = tmp_path / "old.txt"
    old.write_text("x")
    time.sleep(0.02)
    new = tmp_path / "new.txt"
    new.write_text("x")

    result = _recent_files(str(tmp_path), n=100)
    file_paths = [p for p in result if p.is_file()]
    assert file_paths[0].name == "new.txt"
    assert file_paths[1].name == "old.txt"


def test_hidden_entries_excluded(tmp_path):
    """Hidden dirs and files (starting with '.') are excluded."""
    (tmp_path / ".hidden_dir").mkdir()
    (tmp_path / ".hidden_file").write_text("x")
    (tmp_path / "visible.txt").write_text("x")
    (tmp_path / "subdir").mkdir()

    result = _recent_files(str(tmp_path), n=100)
    names = {p.name for p in result}
    assert ".hidden_dir" not in names
    assert ".hidden_file" not in names
    assert "visible.txt" in names
    assert "subdir" in names


def test_n_limit_applied(tmp_path):
    """At most n entries are returned total."""
    for i in range(5):
        (tmp_path / f"dir_{i}").mkdir()
    for i in range(5):
        (tmp_path / f"file_{i}.txt").write_text("x")

    result = _recent_files(str(tmp_path), n=4)
    assert len(result) == 4


def test_nonexistent_path_returns_empty():
    """A missing path returns an empty list without raising."""
    assert _recent_files("/nonexistent/path/xyz", n=10) == []


def test_only_dirs_no_files(tmp_path):
    """Works correctly when the folder contains only subdirectories."""
    (tmp_path / "sub1").mkdir()
    (tmp_path / "sub2").mkdir()

    result = _recent_files(str(tmp_path), n=100)
    assert len(result) == 2
    assert all(p.is_dir() for p in result)


def test_only_files_no_dirs(tmp_path):
    """Works correctly when the folder contains only files."""
    (tmp_path / "a.txt").write_text("x")
    (tmp_path / "b.txt").write_text("x")

    result = _recent_files(str(tmp_path), n=100)
    assert len(result) == 2
    assert all(p.is_file() for p in result)


def test_dirs_included_in_results(tmp_path):
    """Requirement 5.1: subdirectories are included in the scan results."""
    (tmp_path / "subdir").mkdir()
    (tmp_path / "file.txt").write_text("x")

    result = _recent_files(str(tmp_path), n=100)
    names = {p.name for p in result}
    assert "subdir" in names
    assert "file.txt" in names


def test_open_path_popen_args():
    """_open_path uses start_new_session=True and DEVNULL for stdout/stderr."""
    with patch("subprocess.Popen") as mock_popen:
        mock_popen.return_value = MagicMock()
        _open_path("/tmp/test.txt")

        mock_popen.assert_called_once()
        args, kwargs = mock_popen.call_args
        assert args[0] == ["xdg-open", "/tmp/test.txt"]
        assert kwargs["start_new_session"] is True
        assert kwargs["stdout"] == subprocess.DEVNULL
        assert kwargs["stderr"] == subprocess.DEVNULL
