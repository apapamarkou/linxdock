"""File operation helpers: move to trash, move into a folder, and confirmation dialog."""

from __future__ import annotations

import logging
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtCore import QFile

logger = logging.getLogger(__name__)


@dataclass
class Result:
    """Outcome of a single file operation."""

    path: Path
    ok: bool
    error: str = ""


def move_to_trash(paths: list[Path]) -> list[Result]:
    """Move *paths* to the system trash.

    Returns one Result per path.  Uses Qt's QFile.moveToTrash so the
    platform trash mechanism is respected.
    """
    results: list[Result] = []
    for path in paths:
        qfile = QFile(str(path))
        ok = qfile.moveToTrash()
        if ok:
            results.append(Result(path=path, ok=True))
        else:
            error = qfile.errorString() or "moveToTrash failed"
            logger.warning("move_to_trash: %s — %s", path, error)
            results.append(Result(path=path, ok=False, error=error))
    return results


def move_into(paths: list[Path], target_dir: Path) -> list[Result]:
    """Move *paths* into *target_dir*.

    Rules (Req 10.5, 10.6):
    - If the target_dir is the item's current parent, skip it (no-op).
    - If the item is the target_dir itself, skip it.
    - If a file with the same name already exists in target_dir, skip it
      and report a collision error.
    - On any other error, report it without raising.
    """
    results: list[Result] = []
    for path in paths:
        src = Path(os.path.abspath(path))
        target = target_dir.resolve()

        # Req 10.6: same parent → ignore (compare resolved parents)
        if src.parent.resolve() == target:
            logger.debug("move_into: %s is already in %s, skipping", src, target)
            results.append(Result(path=src, ok=False, error="Already in target folder"))
            continue

        # Req 10.6: item is the target itself → ignore (compare resolved paths)
        if src.resolve() == target:
            logger.debug("move_into: source and target are the same: %s, skipping", src)
            results.append(
                Result(path=src, ok=False, error="Source and target are the same")
            )
            continue

        # Check: moving a folder into itself or its child
        if src.is_dir() and not src.is_symlink():
            try:
                target.relative_to(src.resolve())
                logger.warning(
                    "move_into: cannot move folder into itself or its child: %s -> %s",
                    src,
                    target,
                )
                results.append(
                    Result(path=src, ok=False, error="Cannot move a folder into itself")
                )
                continue
            except ValueError:
                pass

        dest = target / src.name

        # Req 10.5: collision → skip, report
        if dest.exists():
            msg = f"'{src.name}' already exists in target folder"
            logger.warning("move_into: %s", msg)
            results.append(Result(path=src, ok=False, error=msg))
            continue

        try:
            shutil.move(str(src), str(dest))
            results.append(Result(path=src, ok=True))
        except OSError as exc:
            logger.warning("move_into: failed to move %s → %s: %s", src, dest, exc)
            results.append(Result(path=src, ok=False, error=str(exc)))

    return results
