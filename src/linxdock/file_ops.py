"""File operation helpers: move to trash, move into a folder, and confirmation dialog."""

from __future__ import annotations

import logging
import shutil
from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtCore import QFile
from PyQt6.QtWidgets import QMessageBox, QWidget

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
        path = path.resolve()
        target = target_dir.resolve()

        # Req 10.6: same parent → ignore
        if path.parent == target:
            logger.debug("move_into: %s is already in %s, skipping", path, target)
            results.append(
                Result(path=path, ok=False, error="Already in target folder")
            )
            continue

        # Req 10.6: item is the target itself → ignore
        if path == target:
            logger.debug(
                "move_into: source and target are the same: %s, skipping", path
            )
            results.append(
                Result(path=path, ok=False, error="Source and target are the same")
            )
            continue

        dest = target / path.name

        # Req 10.5: collision → skip, report
        if dest.exists():
            msg = f"'{path.name}' already exists in target folder"
            logger.warning("move_into: %s", msg)
            results.append(Result(path=path, ok=False, error=msg))
            continue

        try:
            shutil.move(str(path), str(dest))
            results.append(Result(path=path, ok=True))
        except OSError as exc:
            logger.warning("move_into: failed to move %s → %s: %s", path, dest, exc)
            results.append(Result(path=path, ok=False, error=str(exc)))

    return results


def confirm_move(parent: QWidget | None, paths: list[Path], target_label: str) -> bool:
    """Show a confirmation dialog listing *paths* and the *target_label*.

    Returns True when the user confirms, False on cancel.
    """
    names = "\n".join(f"  • {p.name}" for p in paths)
    msg = QMessageBox(parent)
    msg.setWindowTitle("Confirm Move")
    msg.setText(f"Move the following item(s) to {target_label}?")
    msg.setDetailedText(names)
    msg.setStandardButtons(
        QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel
    )
    msg.setDefaultButton(QMessageBox.StandardButton.Ok)
    return msg.exec() == QMessageBox.StandardButton.Ok
