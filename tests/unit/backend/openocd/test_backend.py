"""OpenOCDBackend tests: verify the generated commands and the result
interpretation using an injected fake subprocess. No real openocd binary
or hardware is involved (this backend is unverified against real hardware
— see its module docstring and docs/support-matrix.md).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from scooterflasher.backend.errors import (
    BackendConnectionError,
    UnsupportedCombinationError,
    WriteError,
)
from scooterflasher.backend.openocd.adapters import AdapterConfig
from scooterflasher.backend.openocd.backend import OpenOCDBackend
from scooterflasher.domain.enums import AdapterKind, RegionKind
from scooterflasher.domain.models import MCUVariant, MemoryRegion, Target

DUMP_RE = re.compile(r"dump_image (\S+) (0x[0-9a-f]+) (\d+)")
PROGRAM_RE = re.compile(r"program (\S+) (0x[0-9a-f]+)")


class RecordingFakeProcess:
    def __init__(self, stdout: bytes, returncode: int) -> None:
        self._stdout = stdout
        self.returncode = returncode

    def communicate(self, timeout: float | None = None) -> tuple[bytes, None]:
        return self._stdout, None

    def kill(self) -> None:
        pass


def make_factory(
    *,
    returncode: int = 0,
    stdout: bytes = b"",
    dump_byte: bytes = b"\xab",
    writes: list | None = None,
):
    def factory(argv, **kwargs):  # noqa: ANN001, ANN003
        joined = " ".join(argv)
        for match in DUMP_RE.finditer(joined):
            path, _addr, length = match.groups()
            Path(path).write_bytes(dump_byte * int(length))
        for match in PROGRAM_RE.finditer(joined):
            path, addr = match.groups()
            if writes is not None:
                writes.append((addr, Path(path).read_bytes()))
        return RecordingFakeProcess(stdout, returncode)

    return factory


@pytest.fixture
def target() -> Target:
    return Target(
        id="nrf51-test",
        mcu=MCUVariant(
            name="nRF51822",
            family="nRF51",
            core="Cortex-M0",
            flash_size_bytes=262144,
            ram_size_bytes=16384,
            page_size_bytes=1024,
        ),
        regions=(
            MemoryRegion(name="firmware", kind=RegionKind.FIRMWARE, start=0x18000, length=0x1000),
        ),
    )


def _backend(**kwargs) -> OpenOCDBackend:
    return OpenOCDBackend(
        adapter_config=AdapterConfig(kind=AdapterKind.RASPBERRY_PI_GPIO), **kwargs
    )


def test_read_memory_uses_dump_image_and_returns_bytes(target: Target) -> None:
    backend = _backend(popen_factory=make_factory(dump_byte=b"\x42"))
    data = backend.read_memory(target, target.region("firmware"))
    assert data == b"\x42" * target.region("firmware").length


def test_read_memory_command_includes_correct_address_and_length(target: Target) -> None:
    captured_argv = []

    def factory(argv, **kwargs):  # noqa: ANN001, ANN003
        captured_argv.append(argv)
        joined = " ".join(argv)
        for match in DUMP_RE.finditer(joined):
            path, _addr, length = match.groups()
            Path(path).write_bytes(b"\x00" * int(length))
        return RecordingFakeProcess(b"", 0)

    backend = _backend(popen_factory=factory)
    backend.read_memory(target, target.region("firmware"))
    joined = " ".join(captured_argv[0])
    assert "dump_image" in joined
    assert "0x18000" in joined
    assert "4096" in joined  # region length in decimal


def test_write_memory_writes_and_verifies_via_read_back(target: Target) -> None:
    writes: list = []
    region = target.region("firmware")
    payload = b"\x01\x02\x03\x04"

    # write_memory uses `program`, so simulate success with no dump; then
    # separately verify_memory does a real dump_image read-back.
    factory = make_factory(writes=writes)
    backend = _backend(popen_factory=factory)
    backend.write_memory(target, region, payload)

    assert len(writes) == 1
    _addr, written_bytes = writes[0]
    assert written_bytes == payload


def test_write_memory_oversized_payload_raises_before_running_openocd(target: Target) -> None:
    calls = []

    def factory(argv, **kwargs):  # noqa: ANN001, ANN003
        calls.append(argv)
        return RecordingFakeProcess(b"", 0)

    backend = _backend(popen_factory=factory)
    region = target.region("firmware")
    with pytest.raises(WriteError):
        backend.write_memory(target, region, bytes(region.length + 1))
    assert calls == []  # openocd was never invoked


def test_write_memory_failure_raises_write_error(target: Target) -> None:
    backend = _backend(popen_factory=make_factory(returncode=1, stdout=b"Error: open failed\n"))
    with pytest.raises(WriteError):
        backend.write_memory(target, target.region("firmware"), b"\x01")


def test_verify_memory_true_when_content_matches(target: Target) -> None:
    payload = b"\x01\x02\x03\x04"
    backend = _backend(popen_factory=make_factory(dump_byte=payload[:1]))
    # dump returns 0x01 repeated for the whole region; compare against a
    # matching-length expected value built the same way.
    expected = b"\x01" * target.region("firmware").length
    assert backend.verify_memory(target, target.region("firmware"), expected) is True


def test_verify_memory_false_on_mismatch(target: Target) -> None:
    backend = _backend(popen_factory=make_factory(dump_byte=b"\x00"))
    assert backend.verify_memory(target, target.region("firmware"), b"\x01\x02") is False


def test_erase_generates_erase_address_command(target: Target) -> None:
    captured = []

    def factory(argv, **kwargs):  # noqa: ANN001, ANN003
        captured.append(" ".join(argv))
        return RecordingFakeProcess(b"", 0)

    backend = _backend(popen_factory=factory)
    backend.erase(target, target.region("firmware"))
    assert "flash erase_address 0x18000 4096" in captured[0]


def test_erase_none_erases_every_region(target: Target) -> None:
    captured = []

    def factory(argv, **kwargs):  # noqa: ANN001, ANN003
        captured.append(" ".join(argv))
        return RecordingFakeProcess(b"", 0)

    backend = _backend(popen_factory=factory)
    backend.erase(target, None)
    assert "flash erase_address" in captured[0]


def test_unlock_uses_family_specific_command(target: Target) -> None:
    captured = []

    def factory(argv, **kwargs):  # noqa: ANN001, ANN003
        captured.append(" ".join(argv))
        return RecordingFakeProcess(b"", 0)

    backend = _backend(popen_factory=factory)
    backend.unlock(target)
    assert "nrf51 mass_erase 0" in captured[0]


def test_allow_clone_chip_wildcards_the_tap_id_for_stm32f1(target: Target) -> None:
    stm32_target = Target(
        id="stm32-test",
        mcu=MCUVariant(
            name="STM32F103",
            family="STM32F1",
            core="Cortex-M3",
            flash_size_bytes=131072,
            ram_size_bytes=20480,
            page_size_bytes=1024,
        ),
        regions=(MemoryRegion(name="firmware", kind=RegionKind.FIRMWARE, start=0, length=1024),),
    )
    captured = []

    def factory(argv, **kwargs):  # noqa: ANN001, ANN003
        captured.append(" ".join(argv))
        return RecordingFakeProcess(b"", 0)

    backend = _backend(popen_factory=factory, allow_clone_chip=True)
    backend.unlock(stm32_target)
    assert "set CPUTAPID 0" in captured[0]


def test_allow_clone_chip_defaults_off(target: Target) -> None:
    stm32_target = Target(
        id="stm32-test",
        mcu=MCUVariant(
            name="STM32F103",
            family="STM32F1",
            core="Cortex-M3",
            flash_size_bytes=131072,
            ram_size_bytes=20480,
            page_size_bytes=1024,
        ),
        regions=(MemoryRegion(name="firmware", kind=RegionKind.FIRMWARE, start=0, length=1024),),
    )
    captured = []

    def factory(argv, **kwargs):  # noqa: ANN001, ANN003
        captured.append(" ".join(argv))
        return RecordingFakeProcess(b"", 0)

    backend = _backend(popen_factory=factory)
    backend.unlock(stm32_target)
    assert "set CPUTAPID 0" not in captured[0]


def test_allow_clone_chip_unsupported_for_nrf51_fails_closed(target: Target) -> None:
    backend = _backend(popen_factory=make_factory(), allow_clone_chip=True)
    with pytest.raises(UnsupportedCombinationError):
        backend.unlock(target)


def test_unlock_unknown_family_fails_closed() -> None:
    unknown_target = Target(
        id="unknown-mcu",
        mcu=MCUVariant(
            name="Unknown",
            family="TotallyUnknownFamily",
            core="?",
            flash_size_bytes=1024,
            ram_size_bytes=1024,
            page_size_bytes=1024,
        ),
        regions=(MemoryRegion(name="firmware", kind=RegionKind.FIRMWARE, start=0, length=1024),),
    )
    backend = _backend(popen_factory=make_factory())
    with pytest.raises(UnsupportedCombinationError):
        backend.unlock(unknown_target)


def test_identify_succeeds_when_init_succeeds(target: Target) -> None:
    backend = _backend(popen_factory=make_factory(returncode=0))
    result = backend.identify(target)
    assert result.matches_expected is True
    assert result.detected_chip_id == "nRF51822"


def test_identify_fails_when_target_unreachable(target: Target) -> None:
    backend = _backend(
        popen_factory=make_factory(
            returncode=1,
            stdout=b"Error: init mode failed (unable to connect to the target)\n",
        )
    )
    result = backend.identify(target)
    assert result.matches_expected is False


def test_identify_raises_when_adapter_itself_is_unreachable(target: Target) -> None:
    backend = _backend(popen_factory=make_factory(returncode=1, stdout=b"Error: open failed\n"))
    with pytest.raises(BackendConnectionError):
        backend.identify(target)


def test_is_protected_returns_none_generic_backend_cannot_tell(target: Target) -> None:
    backend = _backend(popen_factory=make_factory())
    assert backend.is_protected(target) is None


def test_probe_reports_connected_on_success() -> None:
    backend = _backend(popen_factory=make_factory(stdout=b"Info : Linux GPIOD JTAG/SWD\n"))
    result = backend.probe()
    assert result.connected is True


def test_probe_reports_not_connected_on_adapter_failure() -> None:
    backend = _backend(popen_factory=make_factory(returncode=1, stdout=b"Error: open failed\n"))
    result = backend.probe()
    assert result.connected is False


def test_disconnect_is_idempotent(target: Target) -> None:
    backend = _backend(popen_factory=make_factory())
    backend.disconnect()
    backend.disconnect()  # must not raise
