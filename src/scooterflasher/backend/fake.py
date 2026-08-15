"""A deterministic, in-memory fake backend for exercising the full flash
state machine (backup, plan, flash, verify, failure, cancellation, restore)
without any hardware or subprocess involved.
"""

from __future__ import annotations

from scooterflasher.backend.base import IdentifyResult, ProbeResult, ProgrammingBackend
from scooterflasher.backend.errors import (
    BackendConnectionError,
    BackendError,
    ProtectionError,
    WriteError,
)
from scooterflasher.domain.models import MemoryRegion, Target

ERASED_BYTE = 0xFF


class FakeBackend(ProgrammingBackend):
    """In-memory backend with configurable fault injection.

    ``fail_on`` maps a method name (``"probe"``, ``"halt"``, ``"erase"``,
    ``"write_memory"``, ``"verify_memory"``, ``"unlock"``, ``"reset"``) to
    the ``BackendError`` instance to raise the next time that method is
    called; the injected fault fires once, then is cleared, so a test can
    fail one specific step of a multi-step operation.
    """

    def __init__(
        self,
        *,
        chip_id: str = "fake-chip",
        connected: bool = True,
        protected: bool = False,
        mismatched_targets: set[str] | None = None,
        verify_mismatch_regions: set[str] | None = None,
        fail_on: dict[str, BackendError] | None = None,
    ) -> None:
        self.connected = connected
        self.protected = protected
        self.chip_id = chip_id
        self.mismatched_targets = mismatched_targets or set()
        self.verify_mismatch_regions = verify_mismatch_regions or set()
        self._fail_on = dict(fail_on or {})
        self._memory: dict[tuple[str, str], bytearray] = {}
        self.write_log: list[tuple[str, str, int]] = []
        self.disconnect_calls = 0
        self.reset_calls = 0

    def _maybe_fail(self, method: str) -> None:
        exc = self._fail_on.pop(method, None)
        if exc is not None:
            raise exc

    def _buffer(self, target: Target, region: MemoryRegion) -> bytearray:
        key = (target.id, region.name)
        if key not in self._memory:
            self._memory[key] = bytearray([ERASED_BYTE]) * region.length
        return self._memory[key]

    def _require_connected(self) -> None:
        if not self.connected:
            raise BackendConnectionError("fake backend is not connected")

    def probe(self) -> ProbeResult:
        self._maybe_fail("probe")
        if not self.connected:
            raise BackendConnectionError("fake adapter not found")
        return ProbeResult(adapter_description="fake-adapter", connected=True)

    def identify(self, target: Target) -> IdentifyResult:
        self._maybe_fail("identify")
        self._require_connected()
        matches = target.id not in self.mismatched_targets
        return IdentifyResult(
            target_id=target.id,
            detected_chip_id=self.chip_id,
            matches_expected=matches,
        )

    def is_protected(self, target: Target) -> bool | None:
        self._maybe_fail("is_protected")
        self._require_connected()
        return self.protected

    def halt(self, target: Target) -> None:
        self._maybe_fail("halt")
        self._require_connected()

    def read_memory(self, target: Target, region: MemoryRegion) -> bytes:
        self._maybe_fail("read_memory")
        self._require_connected()
        return bytes(self._buffer(target, region))

    def unlock(self, target: Target) -> None:
        self._maybe_fail("unlock")
        self._require_connected()
        self.protected = False

    def erase(self, target: Target, region: MemoryRegion | None) -> None:
        self._maybe_fail("erase")
        self._require_connected()
        if self.protected:
            raise ProtectionError(f"target {target.id!r} is read/write protected")
        regions = target.regions if region is None else (region,)
        for r in regions:
            self._memory[(target.id, r.name)] = bytearray([ERASED_BYTE]) * r.length

    def write_memory(self, target: Target, region: MemoryRegion, data: bytes) -> None:
        self._maybe_fail("write_memory")
        self._require_connected()
        if self.protected:
            raise ProtectionError(f"target {target.id!r} is read/write protected")
        if len(data) > region.length:
            raise WriteError(
                f"{len(data)} bytes do not fit in region {region.name!r} "
                f"({region.length} bytes available)"
            )
        buf = self._buffer(target, region)
        buf[: len(data)] = data
        self.write_log.append((target.id, region.name, len(data)))

    def verify_memory(self, target: Target, region: MemoryRegion, expected: bytes) -> bool:
        self._maybe_fail("verify_memory")
        self._require_connected()
        if region.name in self.verify_mismatch_regions:
            return False
        buf = self._buffer(target, region)
        return bytes(buf[: len(expected)]) == expected

    def reset(self, target: Target) -> None:
        self._maybe_fail("reset")
        self._require_connected()
        self.reset_calls += 1

    def disconnect(self) -> None:
        self.disconnect_calls += 1
        self.connected = False
