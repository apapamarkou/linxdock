"""Locate and empty every FreeDesktop trash directory for the current user.

Besides the home trash (~/.local/share/Trash), files deleted on other mounted
volumes go to that volume's ``$topdir/.Trash/$uid`` or ``$topdir/.Trash-$uid``.
"""

import logging
import os
import shutil
import stat
from pathlib import Path

logger = logging.getLogger(__name__)

# Pseudo / virtual filesystems that never hold a user trash.
_SKIP_FSTYPES = {
    "proc",
    "sysfs",
    "devtmpfs",
    "devpts",
    "tmpfs",
    "cgroup",
    "cgroup2",
    "securityfs",
    "pstore",
    "bpf",
    "debugfs",
    "tracefs",
    "configfs",
    "fusectl",
    "mqueue",
    "hugetlbfs",
    "autofs",
    "efivarfs",
    "binfmt_misc",
    "ramfs",
    "rpc_pipefs",
    "nsfs",
    "overlay",
    "squashfs",
    "fuse.portal",
    "fuse.gvfsd-fuse",
}


def home_trash() -> Path:
    data = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")
    return Path(data) / "Trash"


def _mount_points() -> list[Path]:
    try:
        with open("/proc/self/mounts", encoding="utf-8") as f:
            lines = f.readlines()
    except OSError:
        return []
    mounts = []
    for line in lines:
        parts = line.split()
        if len(parts) < 3 or parts[2] in _SKIP_FSTYPES:
            continue
        # /proc/mounts escapes spaces etc. as octal (\040).
        target = parts[1].encode().decode("unicode_escape")
        mounts.append(Path(target))
    return mounts


def trash_roots() -> list[Path]:
    """Return existing trash roots (each containing ``files/`` and ``info/``)."""
    uid = os.getuid()
    roots = [home_trash()]
    for top in _mount_points():
        admin = top / ".Trash"
        try:
            st = os.lstat(admin)
            if stat.S_ISDIR(st.st_mode) and st.st_mode & stat.S_ISVTX:
                roots.append(admin / str(uid))
        except OSError:
            pass
        roots.append(top / f".Trash-{uid}")
    seen, result = set(), []
    for root in roots:
        try:
            if not (root / "files").is_dir():
                continue
            key = os.stat(root).st_ino, os.stat(root).st_dev
        except OSError:
            continue
        if key not in seen:
            seen.add(key)
            result.append(root)
    return result


def trash_is_empty() -> bool:
    for root in trash_roots():
        try:
            if any((root / "files").iterdir()):
                return False
        except OSError:
            logger.warning("Cannot read trash %s", root)
    return True


def empty_all_trash() -> list[str]:
    """Delete everything in all trash roots; return error messages."""
    errors = []
    for root in trash_roots():
        for subdir in ("files", "info", "expunged"):
            target = root / subdir
            if not target.is_dir():
                continue
            for entry in target.iterdir():
                try:
                    if entry.is_dir() and not entry.is_symlink():
                        shutil.rmtree(entry)
                    else:
                        entry.unlink()
                except OSError as exc:
                    errors.append(str(exc))
                    logger.error("Failed to delete %s: %s", entry, exc)
        try:
            (root / "directorysizes").unlink(missing_ok=True)
        except OSError:
            pass
    return errors
