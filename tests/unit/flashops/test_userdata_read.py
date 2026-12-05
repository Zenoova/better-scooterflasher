from __future__ import annotations

import pytest

from scooterflasher.backend.fake import FakeBackend
from scooterflasher.domain.enums import RegionKind, SupportStatus
from scooterflasher.domain.models import (
    MCUVariant,
    MemoryRegion,
    ScooterProfile,
    SerialNumberRule,
    Target,
)
from scooterflasher.flashops.userdata_read import (
    UserDataUnavailableError,
    read_esc_userdata,
    read_stm32_uid,
)
from scooterflasher.userdata import esc

SN_OFFSET = 32
SN_LENGTH = 14
STM32F1_UID_ADDRESS = 0x1FFFF7E8
STM32F1_UID_LENGTH = 12


def _mcu() -> MCUVariant:
    return MCUVariant(
        name="TestMCU",
        family="Test",
        core="Cortex-M3",
        flash_size_bytes=131072,
        ram_size_bytes=8192,
        page_size_bytes=1024,
    )


def _stm32_target(target_id: str = "esc") -> Target:
    return Target(
        id=target_id,
        mcu=MCUVariant(
            name="STM32F103",
            family="STM32F1",
            core="Cortex-M3",
            flash_size_bytes=131072,
            ram_size_bytes=20480,
            page_size_bytes=1024,
        ),
        regions=(MemoryRegion(name="firmware", kind=RegionKind.FIRMWARE, start=0, length=8192),),
    )


def _target(target_id: str = "esc", userdata_length: int = esc.USERDATA_LENGTH) -> Target:
    return Target(
        id=target_id,
        mcu=_mcu(),
        regions=(
            MemoryRegion(name="firmware", kind=RegionKind.FIRMWARE, start=0, length=8192),
            MemoryRegion(
                name="userdata", kind=RegionKind.USERDATA, start=8192, length=userdata_length
            ),
        ),
    )


def _profile(*targets: Target, rule: SerialNumberRule | None) -> ScooterProfile:
    return ScooterProfile(
        model_id="test-model",
        display_name="Test Model",
        manufacturer="Test",
        targets=targets,
        support_status=SupportStatus.EXPERIMENTAL,
        serial_number_rule=rule,
    )


def _seeded_backend(target: Target, blob: bytes) -> FakeBackend:
    backend = FakeBackend()
    backend.write_memory(target, target.region("userdata"), blob)
    return backend


def test_read_esc_userdata_success() -> None:
    target = _target()
    rule = SerialNumberRule(
        target_id=target.id, region="userdata", offset=SN_OFFSET, length=SN_LENGTH
    )
    profile = _profile(target, rule=rule)

    blob = esc.serialize(
        esc.create_blank(),
        sn_offset=SN_OFFSET,
        sn_length=SN_LENGTH,
        serial="ABC12345678901",
        mileage_km=12.5,
        activated=True,
    )
    backend = _seeded_backend(target, blob)

    result = read_esc_userdata(backend, profile, target)

    assert result.serial == "ABC12345678901"
    assert result.mileage_km == 12.5
    assert result.activated is True


def test_raises_when_no_serial_number_rule() -> None:
    target = _target()
    profile = _profile(target, rule=None)
    backend = _seeded_backend(target, esc.create_blank())

    with pytest.raises(UserDataUnavailableError, match="no serial-number rule"):
        read_esc_userdata(backend, profile, target)


def test_raises_when_rule_targets_a_different_target() -> None:
    # A profile can validly have a serial_number_rule that only applies to
    # one of its targets (e.g. the ESC, not a BLE target) - reading the
    # *other* target must refuse rather than guess.
    esc_target = _target(target_id="esc")
    other_target = _target(target_id="ble")
    rule = SerialNumberRule(
        target_id=esc_target.id, region="userdata", offset=SN_OFFSET, length=SN_LENGTH
    )
    profile = _profile(esc_target, other_target, rule=rule)
    backend = _seeded_backend(other_target, esc.create_blank())

    with pytest.raises(UserDataUnavailableError, match="no serial-number rule"):
        read_esc_userdata(backend, profile, other_target)


def test_raises_when_region_length_does_not_match_esc_layout() -> None:
    target = _target(userdata_length=1024)  # one byte off from esc.USERDATA_LENGTH
    rule = SerialNumberRule(
        target_id=target.id, region="userdata", offset=SN_OFFSET, length=SN_LENGTH
    )
    profile = _profile(target, rule=rule)
    backend = FakeBackend()

    with pytest.raises(UserDataUnavailableError, match="not the .* layout"):
        read_esc_userdata(backend, profile, target)


def test_raises_when_blob_has_no_magic() -> None:
    target = _target()
    rule = SerialNumberRule(
        target_id=target.id, region="userdata", offset=SN_OFFSET, length=SN_LENGTH
    )
    profile = _profile(target, rule=rule)
    # FakeBackend's default buffer is 0xFF-filled - no magic present.
    backend = FakeBackend()

    with pytest.raises(UserDataUnavailableError):
        read_esc_userdata(backend, profile, target)


def test_read_stm32_uid_reads_the_factory_uid_region() -> None:
    target = _stm32_target()
    backend = FakeBackend()
    uid_region = MemoryRegion(
        name="factory-uid",
        kind=RegionKind.OTHER,
        start=STM32F1_UID_ADDRESS,
        length=STM32F1_UID_LENGTH,
        writable=False,
    )
    backend.write_memory(target, uid_region, b"\xaa" * STM32F1_UID_LENGTH)
    # Seeded while unprotected (FakeBackend.write_memory refuses to write
    # to a protected target); protect afterward to prove read_stm32_uid()
    # unlocks before reading, the same way the original's read_uid_stm32() always
    # called `stm32f1x unlock 0` regardless of protection state.
    backend.protected = True

    result = read_stm32_uid(backend, target)

    assert result == b"\xaa" * STM32F1_UID_LENGTH
    assert backend.protected is False


def test_read_stm32_uid_unsupported_family_fails_clearly() -> None:
    target = _target()  # MCU family "Test", not STM32F1
    backend = FakeBackend()

    with pytest.raises(UserDataUnavailableError, match="no factory UID register mapping"):
        read_stm32_uid(backend, target)
