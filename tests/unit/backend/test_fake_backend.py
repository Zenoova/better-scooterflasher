from __future__ import annotations

import pytest

from scooterflasher.backend.errors import (
    BackendConnectionError,
    ProtectionError,
    WriteError,
)
from scooterflasher.backend.fake import ERASED_BYTE, FakeBackend
from scooterflasher.domain.models import Target


def test_read_is_erased_by_default(target: Target) -> None:
    backend = FakeBackend()
    data = backend.read_memory(target, target.region("firmware"))
    assert data == bytes([ERASED_BYTE]) * target.region("firmware").length


def test_write_then_read_round_trips(target: Target) -> None:
    backend = FakeBackend()
    region = target.region("firmware")
    payload = b"\x01\x02\x03\x04"
    backend.write_memory(target, region, payload)
    data = backend.read_memory(target, region)
    assert data[: len(payload)] == payload
    assert data[len(payload) :] == bytes([ERASED_BYTE]) * (region.length - len(payload))


def test_write_oversized_payload_raises_write_error(target: Target) -> None:
    backend = FakeBackend()
    region = target.region("userdata")
    with pytest.raises(WriteError):
        backend.write_memory(target, region, bytes(region.length + 1))


def test_verify_memory_matches_written_data(target: Target) -> None:
    backend = FakeBackend()
    region = target.region("firmware")
    payload = b"hello-firmware"
    backend.write_memory(target, region, payload)
    assert backend.verify_memory(target, region, payload) is True


def test_verify_memory_mismatch_injection(target: Target) -> None:
    backend = FakeBackend(verify_mismatch_regions={"firmware"})
    region = target.region("firmware")
    payload = b"hello-firmware"
    backend.write_memory(target, region, payload)
    assert backend.verify_memory(target, region, payload) is False


def test_erase_resets_region_to_erased_byte(target: Target) -> None:
    backend = FakeBackend()
    region = target.region("firmware")
    backend.write_memory(target, region, b"\x01\x02\x03")
    backend.erase(target, region)
    assert backend.read_memory(target, region) == bytes([ERASED_BYTE]) * region.length


def test_erase_none_mass_erases_all_regions(target: Target) -> None:
    backend = FakeBackend()
    for region in target.regions:
        backend.write_memory(target, region, b"\x99")
    backend.erase(target, None)
    for region in target.regions:
        assert backend.read_memory(target, region) == bytes([ERASED_BYTE]) * region.length


def test_disconnected_backend_raises_on_every_operation(target: Target) -> None:
    backend = FakeBackend(connected=False)
    with pytest.raises(BackendConnectionError):
        backend.probe()
    with pytest.raises(BackendConnectionError):
        backend.identify(target)
    with pytest.raises(BackendConnectionError):
        backend.read_memory(target, target.region("firmware"))


def test_disconnect_is_idempotent(target: Target) -> None:
    backend = FakeBackend()
    backend.disconnect()
    backend.disconnect()
    assert backend.disconnect_calls == 2
    assert backend.connected is False


def test_protected_target_blocks_erase_and_write_until_unlocked(target: Target) -> None:
    backend = FakeBackend(protected=True)
    region = target.region("firmware")
    with pytest.raises(ProtectionError):
        backend.write_memory(target, region, b"\x01")
    with pytest.raises(ProtectionError):
        backend.erase(target, region)

    backend.unlock(target)
    backend.write_memory(target, region, b"\x01")  # no longer raises


def test_identify_reports_mismatch_for_configured_targets(target: Target) -> None:
    backend = FakeBackend(mismatched_targets={target.id})
    result = backend.identify(target)
    assert result.matches_expected is False


def test_fail_on_injection_fires_once_then_clears(target: Target) -> None:
    injected = WriteError("simulated failure")
    backend = FakeBackend(fail_on={"write_memory": injected})
    region = target.region("firmware")

    with pytest.raises(WriteError):
        backend.write_memory(target, region, b"\x01")

    backend.write_memory(target, region, b"\x01")  # second call succeeds
