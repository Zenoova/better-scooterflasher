"""The OpenOCD ``ProgrammingBackend`` implementation.

Every operation spawns one OpenOCD subprocess that runs its commands and
exits (the same one-shot-per-operation model the original used), rather than holding
a persistent session — this keeps the process boundary, and therefore the
exit-code/log-classification contract in ``runner.py``, simple to reason
about and to test without real hardware.

UNVERIFIED AGAINST REAL HARDWARE. This backend is implemented and covered
by tests that inject a fake subprocess to check the generated OpenOCD
commands and the result-interpretation logic, but nobody has run it
against an actual scooter yet — see docs/testing.md and
docs/support-matrix.md. Do not treat any operation here as "tested" until
hardware-in-the-loop evidence exists.
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from scooterflasher.backend.base import IdentifyResult, ProbeResult, ProgrammingBackend
from scooterflasher.backend.errors import BackendConnectionError, BackendError, WriteError
from scooterflasher.backend.openocd.adapters import AdapterConfig, interface_commands
from scooterflasher.backend.openocd.runner import PopenFactory, RunResult, run_openocd
from scooterflasher.backend.openocd.targets import target_config_commands, unlock_command
from scooterflasher.domain.models import MemoryRegion, Target


def _tcl_path(path: Path) -> str:
    # Tcl (and therefore OpenOCD's config file parser) treats backslashes as
    # escape characters, so paths must use forward slashes even on Windows.
    return str(path).replace("\\", "/")


class OpenOCDBackend(ProgrammingBackend):
    def __init__(
        self,
        *,
        adapter_config: AdapterConfig,
        openocd_path: str = "openocd",
        timeout: float = 60.0,
        allow_clone_chip: bool = False,
        popen_factory: PopenFactory = subprocess.Popen,
    ) -> None:
        self.adapter_config = adapter_config
        self.openocd_path = openocd_path
        self.timeout = timeout
        self.allow_clone_chip = allow_clone_chip
        self.popen_factory = popen_factory
        self._connected = True

    def _run(self, target: Target, extra_commands: list[str], *, halt_first: bool) -> RunResult:
        argv = [self.openocd_path]
        argv += interface_commands(self.adapter_config)
        argv += target_config_commands(target.mcu.family, allow_clone_chip=self.allow_clone_chip)
        argv += ["-c", "init"]
        if halt_first:
            argv += ["-c", "reset halt"]
        argv += extra_commands
        argv += ["-c", "shutdown"]
        return run_openocd(argv, timeout=self.timeout, popen_factory=self.popen_factory)

    def _raise_if_failed(
        self, result: RunResult, action: str, error_cls: type[BackendError] = BackendError
    ) -> None:
        if not result.succeeded:
            reasons = "; ".join(e.message for e in result.critical_events)
            reasons = reasons or f"openocd exited with code {result.exit_code}"
            raise error_cls(f"{action} failed: {reasons}")

    def probe(self) -> ProbeResult:
        argv = [
            self.openocd_path,
            *interface_commands(self.adapter_config),
            "-c",
            "init",
            "-c",
            "shutdown",
        ]
        result = run_openocd(argv, timeout=self.timeout, popen_factory=self.popen_factory)
        adapter_lines = [e.line for e in result.events if e.message == "Found adapter"]
        return ProbeResult(
            adapter_description=adapter_lines[0]
            if adapter_lines
            else self.adapter_config.kind.value,
            connected=result.succeeded,
        )

    def identify(self, target: Target) -> IdentifyResult:
        result = self._run(target, [], halt_first=False)
        adapter_unreachable = any(
            "Could not open the adapter" in e.message for e in result.critical_events
        )
        if adapter_unreachable:
            self._raise_if_failed(
                result,
                f"connect to adapter for {target.id!r}",
                error_cls=BackendConnectionError,
            )
        return IdentifyResult(
            target_id=target.id,
            detected_chip_id=target.mcu.name if result.succeeded else None,
            matches_expected=result.succeeded,
            notes=(
                "coarse-grained: confirms the configured target family responded to "
                "OpenOCD's init/examine, not an exact chip ID/part-number comparison"
            ),
        )

    def is_protected(self, target: Target) -> bool | None:
        # No generic, chip-family-independent OpenOCD command exists for
        # this; per-family protection-state commands are a documented gap.
        return None

    def halt(self, target: Target) -> None:
        result = self._run(target, [], halt_first=True)
        self._raise_if_failed(result, f"halt {target.id!r}")

    def read_memory(self, target: Target, region: MemoryRegion) -> bytes:
        with tempfile.TemporaryDirectory() as tmp_dir:
            out_path = Path(tmp_dir) / "dump.bin"
            commands = [
                "-c",
                f"dump_image {_tcl_path(out_path)} {region.start:#x} {region.length}",
            ]
            result = self._run(target, commands, halt_first=True)
            self._raise_if_failed(result, f"read region {region.name!r} on {target.id!r}")
            data = out_path.read_bytes() if out_path.exists() else b""
            if len(data) != region.length:
                raise BackendError(
                    f"dump_image for region {region.name!r} on {target.id!r} produced "
                    f"{len(data)} bytes, expected {region.length}"
                )
            return data

    def unlock(self, target: Target) -> None:
        command = unlock_command(target.mcu.family)
        result = self._run(target, ["-c", command], halt_first=True)
        self._raise_if_failed(result, f"unlock {target.id!r}")

    def erase(self, target: Target, region: MemoryRegion | None) -> None:
        regions = target.regions if region is None else (region,)
        commands: list[str] = []
        for r in regions:
            commands += ["-c", f"flash erase_address {r.start:#x} {r.length}"]
        result = self._run(target, commands, halt_first=True)
        self._raise_if_failed(result, f"erase {target.id!r}")

    def write_memory(self, target: Target, region: MemoryRegion, data: bytes) -> None:
        if len(data) > region.length:
            raise WriteError(
                f"{len(data)} bytes do not fit in region {region.name!r} "
                f"({region.length} bytes available)"
            )
        with tempfile.TemporaryDirectory() as tmp_dir:
            in_path = Path(tmp_dir) / "write.bin"
            in_path.write_bytes(data)
            commands = ["-c", f"program {_tcl_path(in_path)} {region.start:#x}"]
            result = self._run(target, commands, halt_first=True)
            self._raise_if_failed(
                result, f"write region {region.name!r} on {target.id!r}", error_cls=WriteError
            )

    def verify_memory(self, target: Target, region: MemoryRegion, expected: bytes) -> bool:
        actual = self.read_memory(target, region)
        return actual[: len(expected)] == expected

    def reset(self, target: Target) -> None:
        result = self._run(target, ["-c", "reset run"], halt_first=False)
        self._raise_if_failed(result, f"reset {target.id!r}")

    def disconnect(self) -> None:
        # One-shot-subprocess-per-operation model: nothing persistent to
        # release, but disconnect() must still be safe to call more than once.
        self._connected = False
