"""File scanning and opening utilities for folder dock icons."""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

_GRID_MAX_COLS = 5
_GRID_MAX_ROWS = 5


def _recent_files(folder_path: str, n: int = 25) -> list[Path]:
    """Return up to *n* entries from *folder_path*: subdirectories first (sorted
    by name), then regular files (sorted newest first).  Hidden entries
    (names starting with '.') are excluded."""
    try:
        p = Path(folder_path)
        if not p.is_dir():
            return []
        dirs: list[Path] = []
        file_entries: list[tuple[float, Path]] = []
        for child in p.iterdir():
            if child.name.startswith("."):
                continue
            if child.is_dir():
                dirs.append(child)
            elif child.is_file():
                try:
                    file_entries.append((child.stat().st_mtime, child))
                except OSError:
                    pass
        dirs.sort(key=lambda d: d.name.lower())
        file_entries.sort(reverse=True)  # newest first
        combined = dirs + [child for _, child in file_entries]
        return combined[:n]
    except OSError:
        return []


def _open_path(path: str) -> None:
    """Open a file or directory with the default application via xdg-open."""
    import subprocess

    try:
        subprocess.Popen(
            ["xdg-open", path],
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        logger.debug("xdg-open %s", path)
    except OSError as exc:
        logger.warning("xdg-open failed for %s: %s", path, exc)


def drop_files_into_folder(
    urls: list, dest_folder: str, move: bool = False
) -> list[str]:
    """Copy or move a list of file URLs into *dest_folder*.

    Parameters
    ----------
    urls:
        List of ``QUrl`` objects (or any object with a ``toLocalFile()`` method).
    dest_folder:
        Destination directory path.
    move:
        If *True*, move files instead of copying them.

    Returns
    -------
    List of destination paths that were successfully written.
    """
    import shutil

    dest = Path(dest_folder)
    copied: list[str] = []

    for url in urls:
        src = url.toLocalFile()
        if not src:
            continue
        src_path = Path(src)
        dst_path = dest / src_path.name

        # Avoid clobbering: if name exists, insert a numeric suffix.
        if dst_path.exists() and dst_path.resolve() != src_path.resolve():
            stem, suffix = dst_path.stem, dst_path.suffix
            n = 1
            while dst_path.exists():
                dst_path = dest / f"{stem} ({n}){suffix}"
                n += 1

        try:
            if move:
                shutil.move(str(src_path), str(dst_path))
                logger.info("Moved %s → %s", src_path, dst_path)
            else:
                if src_path.is_dir():
                    shutil.copytree(str(src_path), str(dst_path))
                else:
                    shutil.copy2(str(src_path), str(dst_path))
                logger.info("Copied %s → %s", src_path, dst_path)
            copied.append(str(dst_path))
        except (OSError, shutil.Error) as exc:
            logger.error("Drop copy/move failed for %s: %s", src, exc)

    return copied
