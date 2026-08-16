"""Environment checks shared by ``scooterflasher doctor`` and the GUI's
Doctor tab, so both surfaces run the exact same checks."""

from __future__ import annotations

import shutil
import sys
from dataclasses import dataclass

from scooterflasher import __version__
from scooterflasher.config import paths


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str


def run_checks() -> list[Check]:
    checks: list[Check] = []

    python_ok = sys.version_info >= (3, 11)
    python_detail = f"{sys.version.split()[0]} ({'ok' if python_ok else 'needs >= 3.11'})"
    checks.append(Check("python-version", python_ok, python_detail))

    checks.append(Check("scooterflasher-version", True, __version__))

    openocd_path = shutil.which("openocd")
    checks.append(
        Check(
            "openocd",
            openocd_path is not None,
            openocd_path or "not found on PATH — required for the OpenOCD backend",
        )
    )

    for label, resolver in (
        ("config-dir", paths.config_dir),
        ("cache-dir", paths.cache_dir),
        ("data-dir", paths.data_dir),
        ("backup-dir", paths.backup_dir),
        ("log-dir", paths.log_dir),
    ):
        try:
            resolved = resolver()
            checks.append(Check(label, True, str(resolved)))
        except OSError as exc:
            checks.append(Check(label, False, f"could not create: {exc}"))

    return checks
