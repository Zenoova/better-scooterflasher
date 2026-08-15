"""The backend-neutral programming API every backend (fake, OpenOCD, ...) implements.

No backend may decide success from a friendly log line alone: callers treat
a normal return as success and any raised ``BackendError`` (see
``scooterflasher.backend.errors``) as authoritative failure. Read-back
verification is a separate, explicit step (`verify_memory`), never inferred
from a write call succeeding.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from scooterflasher.domain.models import MemoryRegion, Target


@dataclass(frozen=True)
class ProbeResult:
    adapter_description: str
    connected: bool
    target_voltage_mv: int | None = None
    notes: str = ""


@dataclass(frozen=True)
class IdentifyResult:
    target_id: str
    detected_chip_id: str | None
    matches_expected: bool
    notes: str = ""


class ProgrammingBackend(ABC):
    """Probe, identify, halt, read, backup, unlock, erase, write, verify,
    reset, and disconnect — implemented per adapter/protocol, never coupled
    to any specific model's business rules.
    """

    @abstractmethod
    def probe(self) -> ProbeResult:
        """Connect read-only and report what is detectable, without halting
        or otherwise disturbing the target."""

    @abstractmethod
    def identify(self, target: Target) -> IdentifyResult:
        """Read the target's chip/core identifier and compare it against
        the expected MCU for ``target``."""

    @abstractmethod
    def is_protected(self, target: Target) -> bool | None:
        """Whether the target currently has read/write protection enabled.

        Returns ``None`` when the adapter/protocol cannot determine this."""

    @abstractmethod
    def halt(self, target: Target) -> None:
        """Halt the core so memory operations are safe to perform."""

    @abstractmethod
    def read_memory(self, target: Target, region: MemoryRegion) -> bytes:
        """Read exactly ``region.length`` bytes starting at ``region.start``."""

    @abstractmethod
    def unlock(self, target: Target) -> None:
        """Remove read/write protection. May erase the target as a side
        effect; callers must have obtained explicit confirmation first."""

    @abstractmethod
    def erase(self, target: Target, region: MemoryRegion | None) -> None:
        """Erase ``region``, or the whole target when ``region`` is None
        (mass erase)."""

    @abstractmethod
    def write_memory(self, target: Target, region: MemoryRegion, data: bytes) -> None:
        """Write ``data`` starting at ``region.start``. ``len(data)`` must
        not exceed ``region.length``."""

    @abstractmethod
    def verify_memory(self, target: Target, region: MemoryRegion, expected: bytes) -> bool:
        """Read back ``len(expected)`` bytes from ``region.start`` and
        return whether they match ``expected`` byte-for-byte."""

    @abstractmethod
    def reset(self, target: Target) -> None:
        """Reset and resume the target."""

    @abstractmethod
    def disconnect(self) -> None:
        """Release the adapter. Must be safe to call more than once."""
