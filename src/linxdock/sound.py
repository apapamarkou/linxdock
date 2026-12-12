"""Play the dock's bundled sound effects (fire-and-forget, never raises)."""

import logging
import shutil
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

SOUNDS_DIR = Path(__file__).parent / "sounds"

_players: dict = {}  # name -> (QMediaPlayer, QAudioOutput), kept alive for reuse

# Fallback command-line players, tried in order when QtMultimedia is missing.
_CLI_PLAYERS = (
    ("pw-play", []),
    ("mpv", ["--no-video", "--really-quiet"]),
    ("ffplay", ["-nodisp", "-autoexit", "-loglevel", "quiet"]),
    ("paplay", []),
)


def _play_qt(path: Path) -> bool:
    try:
        from PyQt6.QtCore import QUrl
        from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
    except ImportError:
        return False
    entry = _players.get(path.name)
    if entry is None:
        player = QMediaPlayer()
        output = QAudioOutput()
        player.setAudioOutput(output)
        player.setSource(QUrl.fromLocalFile(str(path)))
        entry = _players[path.name] = (player, output)
    player = entry[0]
    player.setPosition(0)
    player.play()
    return True


def _play_cli(path: Path) -> bool:
    for exe, args in _CLI_PLAYERS:
        cmd = shutil.which(exe)
        if cmd:
            subprocess.Popen(
                [cmd, *args, str(path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return True
    return False


def play_sound(name: str) -> None:
    """Play ``sounds/<name>`` asynchronously."""
    path = SOUNDS_DIR / name
    if not path.is_file():
        logger.warning("Sound file missing: %s", path)
        return
    try:
        if not _play_qt(path) and not _play_cli(path):
            logger.debug("No audio backend available for %s", name)
    except Exception:  # pragma: no cover - purely cosmetic
        logger.exception("Failed to play %s", name)
