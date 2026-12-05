"""Stable process exit codes for the Better ScooterFlasher CLI.

These values are part of the public automation contract: scripts calling the
CLI may branch on them, so existing codes must never be renumbered or
repurposed. Add new codes at the end of the enum.
"""

from __future__ import annotations

from enum import IntEnum


class ExitCode(IntEnum):
    OK = 0
    GENERAL_ERROR = 1
    USAGE_ERROR = 2
    CONNECTION_ERROR = 10
    PERMISSION_ERROR = 11
    HARDWARE_MISMATCH = 12
    UNSUPPORTED_COMBINATION = 13
    PROTECTION_ERROR = 14
    ARTIFACT_ERROR = 15
    WRITE_ERROR = 16
    VERIFICATION_ERROR = 17
    POST_FLASH_CHECK_FAILED = 18
    CONFIRMATION_REQUIRED = 19
    CANCELLED = 20
