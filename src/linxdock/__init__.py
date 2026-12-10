"""linxdock - A macOS-style dock panel for Linux."""

import importlib.metadata
import logging

__app_name__ = "linxdock"
__author__ = "linxdock contributors"

_FALLBACK_VERSION = "0.1.0-dev"

try:
    __version__ = importlib.metadata.version("linxdock")
except importlib.metadata.PackageNotFoundError:
    logging.getLogger(__name__).warning(
        "Package 'linxdock' not found in installed metadata; "
        "using fallback version %s (running from source?)",
        _FALLBACK_VERSION,
    )
    __version__ = _FALLBACK_VERSION
