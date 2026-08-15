"""Errors raised by programming backends.

Each maps onto a distinct CLI exit code (see ``scooterflasher.exit_codes``)
so callers can distinguish connection, permission, hardware-mismatch,
protection, write, and verification failures instead of a single generic
error.
"""

from __future__ import annotations


class BackendError(Exception):
    """Base class for all backend failures."""


class BackendConnectionError(BackendError):
    """Could not connect to the adapter or the target."""


class BackendPermissionError(BackendError):
    """The adapter could not be accessed due to OS permissions."""


class TargetMismatchError(BackendError):
    """Detected hardware does not match the selected profile/target."""


class UnsupportedCombinationError(BackendError):
    """The requested model/target/adapter combination is not supported."""


class ProtectionError(BackendError):
    """The target has read/write protection enabled."""


class ArtifactError(BackendError):
    """A firmware artifact is missing, oversized, or incompatible."""


class WriteError(BackendError):
    """A write to target memory failed."""


class VerificationError(BackendError):
    """Read-back verification did not match the expected content."""


class BackendTimeoutError(BackendError):
    """The backend did not respond within the expected time."""


class DisconnectedError(BackendError):
    """The target or adapter disconnected unexpectedly mid-operation."""
