"""Unit tests for file_ops: move_into and move_to_trash helpers.

Uses tmp_path; no Qt GUI is exercised in the move_into tests.
"""

from pathlib import Path
from unittest.mock import patch


from linxdock.file_ops import move_into, move_to_trash

# ---------------------------------------------------------------------------
# move_into
# ---------------------------------------------------------------------------


def test_move_into_happy_path(tmp_path: Path) -> None:
    """A file is moved into the target directory."""
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    target = tmp_path / "target"
    target.mkdir()
    file = src_dir / "hello.txt"
    file.write_text("hello")

    results = move_into([file], target)

    assert len(results) == 1
    assert results[0].ok is True
    assert not file.exists(), "original should have moved"
    assert (target / "hello.txt").read_text() == "hello"


def test_move_into_collision(tmp_path: Path) -> None:
    """Existing file in target is not overwritten; Result reports error."""
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    target = tmp_path / "target"
    target.mkdir()
    file = src_dir / "data.txt"
    file.write_text("new")
    existing = target / "data.txt"
    existing.write_text("original")

    results = move_into([file], target)

    assert len(results) == 1
    result = results[0]
    assert result.ok is False
    assert "already exists" in result.error
    assert file.exists(), "source should not have been removed"
    assert existing.read_text() == "original", "existing file must not be overwritten"


def test_move_into_same_parent(tmp_path: Path) -> None:
    """File already in the target directory is skipped (Req 10.6)."""
    target = tmp_path / "folder"
    target.mkdir()
    file = target / "readme.txt"
    file.write_text("content")

    results = move_into([file], target)

    assert len(results) == 1
    assert results[0].ok is False
    assert "already in target" in results[0].error.lower()
    assert file.exists(), "file must not have been touched"


def test_move_into_self_drop(tmp_path: Path) -> None:
    """Dropping a directory onto itself is ignored (Req 10.6)."""
    folder = tmp_path / "myfolder"
    folder.mkdir()

    results = move_into([folder], folder)

    assert len(results) == 1
    assert results[0].ok is False
    assert folder.exists()


def test_move_into_multiple_mixed(tmp_path: Path) -> None:
    """Multiple items: good move + collision both reported correctly."""
    src = tmp_path / "src"
    src.mkdir()
    target = tmp_path / "target"
    target.mkdir()

    good = src / "good.txt"
    good.write_text("g")
    bad = src / "bad.txt"
    bad.write_text("new")
    (target / "bad.txt").write_text("old")

    results = move_into([good, bad], target)

    ok_results = [r for r in results if r.ok]
    fail_results = [r for r in results if not r.ok]
    assert len(ok_results) == 1
    assert len(fail_results) == 1
    assert (target / "good.txt").exists()
    assert (target / "bad.txt").read_text() == "old"


def test_move_into_symlink_preserved(tmp_path: Path) -> None:
    """Moving a symlink preserves it; target file stays in place."""
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    target = tmp_path / "target"
    target.mkdir()

    real_file = src_dir / "real.txt"
    real_file.write_text("original content")

    link = src_dir / "link.txt"
    link.symlink_to(real_file)

    results = move_into([link], target)

    assert len(results) == 1
    assert results[0].ok is True
    assert results[0].path == link

    moved_link = target / "link.txt"
    assert moved_link.exists()
    assert moved_link.is_symlink(), "symlink should be preserved"
    assert moved_link.read_text() == "original content"

    assert real_file.exists(), "original file should remain"
    assert real_file.read_text() == "original content"
    assert not link.exists(), "source symlink should be gone"


def test_move_into_folder_into_self(tmp_path: Path) -> None:
    """Moving a folder into its own subfolder fails and leaves folder unchanged."""
    folder = tmp_path / "myfolder"
    folder.mkdir()
    subfolder = folder / "sub"
    subfolder.mkdir()

    results = move_into([folder], subfolder)

    assert len(results) == 1
    assert results[0].ok is False
    assert "cannot move a folder into itself" in results[0].error.lower()
    assert folder.exists()
    assert subfolder.exists()
    assert (subfolder / "myfolder").exists() is False


# ---------------------------------------------------------------------------
# move_to_trash
# ---------------------------------------------------------------------------


def test_move_to_trash_success(tmp_path: Path) -> None:
    """move_to_trash reports ok=True when QFile.moveToTrash succeeds."""
    file = tmp_path / "trash_me.txt"
    file.write_text("bye")

    with patch("linxdock.file_ops.QFile") as MockQFile:
        instance = MockQFile.return_value
        instance.moveToTrash.return_value = True
        instance.errorString.return_value = ""

        results = move_to_trash([file])

    assert len(results) == 1
    assert results[0].ok is True


def test_move_to_trash_failure(tmp_path: Path) -> None:
    """move_to_trash reports ok=False and captures errorString on failure."""
    file = tmp_path / "no_trash.txt"
    file.write_text("data")

    with patch("linxdock.file_ops.QFile") as MockQFile:
        instance = MockQFile.return_value
        instance.moveToTrash.return_value = False
        instance.errorString.return_value = "No trash available"

        results = move_to_trash([file])

    assert len(results) == 1
    result = results[0]
    assert result.ok is False
    assert "No trash available" in result.error
