"""Resolve platform-appropriate directories for Better ScooterFlasher state.

All persistent state lives under directories resolved via ``platformdirs``
rather than a hardcoded ``~/.scooterflasher``. Setting the
``SCOOTERFLASHER_HOME`` environment variable overrides every path below to
live under a single directory, which the test suite uses to keep runs
hermetic and to let advanced users relocate all state at once.
"""

from __future__ import annotations

import os
from pathlib import Path

from platformdirs import PlatformDirs

_APP_NAME = "scooterflasher"
_APP_AUTHOR = "scooterflasher"

_dirs = PlatformDirs(appname=_APP_NAME, appauthor=_APP_AUTHOR, roaming=True)


def _override_root() -> Path | None:
    value = os.environ.get("SCOOTERFLASHER_HOME")
    return Path(value).expanduser() if value else None


def _resolve(sub: str, platformdirs_path: str) -> Path:
    root = _override_root()
    path = (root / sub) if root is not None else Path(platformdirs_path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_dir() -> Path:
    return _resolve("config", _dirs.user_config_dir)


def cache_dir() -> Path:
    return _resolve("cache", _dirs.user_cache_dir)


def data_dir() -> Path:
    return _resolve("data", _dirs.user_data_dir)


def log_dir() -> Path:
    return _resolve("logs", _dirs.user_log_dir)


def backup_dir() -> Path:
    return _resolve("backups", str(Path(_dirs.user_data_dir) / "backups"))


def catalog_cache_dir() -> Path:
    return _resolve("catalogs", str(Path(_dirs.user_cache_dir) / "catalogs"))


def report_dir() -> Path:
    return _resolve("reports", str(Path(_dirs.user_data_dir) / "reports"))
