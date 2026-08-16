"""Map internal exceptions onto stable CLI exit codes."""

from __future__ import annotations

import click

from scooterflasher.backend.errors import ArtifactError as BackendArtifactError
from scooterflasher.backend.errors import (
    BackendConnectionError,
    BackendPermissionError,
    BackendTimeoutError,
    DisconnectedError,
    ProtectionError,
    TargetMismatchError,
    UnsupportedCombinationError,
    VerificationError,
    WriteError,
)
from scooterflasher.catalog.errors import CatalogError
from scooterflasher.exit_codes import ExitCode
from scooterflasher.flashops.plan import PlanError
from scooterflasher.flashops.state_machine import ConfirmationRequiredError

_EXIT_CODE_BY_EXCEPTION: tuple[tuple[type[Exception], ExitCode], ...] = (
    (BackendConnectionError, ExitCode.CONNECTION_ERROR),
    (BackendPermissionError, ExitCode.PERMISSION_ERROR),
    (BackendTimeoutError, ExitCode.CONNECTION_ERROR),
    (DisconnectedError, ExitCode.CONNECTION_ERROR),
    (TargetMismatchError, ExitCode.HARDWARE_MISMATCH),
    (UnsupportedCombinationError, ExitCode.UNSUPPORTED_COMBINATION),
    (ProtectionError, ExitCode.PROTECTION_ERROR),
    (BackendArtifactError, ExitCode.ARTIFACT_ERROR),
    (WriteError, ExitCode.WRITE_ERROR),
    (VerificationError, ExitCode.VERIFICATION_ERROR),
    (ConfirmationRequiredError, ExitCode.CONFIRMATION_REQUIRED),
    (PlanError, ExitCode.ARTIFACT_ERROR),
    (CatalogError, ExitCode.ARTIFACT_ERROR),
)


class CliError(click.ClickException):
    def __init__(self, message: str, exit_code: ExitCode) -> None:
        super().__init__(message)
        # click.ClickException.exit_code is annotated ClassVar[int] in its
        # stubs, but a per-instance override is a well-supported runtime
        # idiom for this exact purpose (Command.main() reads e.exit_code).
        self.exit_code = int(exit_code)  # type: ignore[misc]


def wrap_exception(exc: Exception) -> CliError:
    for exc_type, code in _EXIT_CODE_BY_EXCEPTION:
        if isinstance(exc, exc_type):
            return CliError(str(exc), code)
    return CliError(str(exc), ExitCode.GENERAL_ERROR)
