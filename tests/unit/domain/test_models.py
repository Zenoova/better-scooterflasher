"""Unit tests for domain models: validation must reject ambiguous, overlapping,
incomplete, or out-of-bounds data close to its source.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from scooterflasher.domain.enums import AdapterKind, Capability, RegionKind, SupportStatus
from scooterflasher.domain.models import (
    AdapterConstraint,
    ArtifactConstraint,
    CapabilityStatus,
    FirmwareArtifact,
    MCUVariant,
    MemoryRegion,
    ScooterProfile,
    SerialNumberRule,
    Target,
    UserDataFieldSpec,
    UserDataLayout,
)


def _mcu() -> MCUVariant:
    return MCUVariant(
        name="nRF51822-QFAC",
        family="nRF51",
        core="Cortex-M0",
        flash_size_bytes=256 * 1024,
        ram_size_bytes=16 * 1024,
        page_size_bytes=1024,
    )


def _region(name: str, kind: RegionKind, start: int, length: int) -> MemoryRegion:
    return MemoryRegion(name=name, kind=kind, start=start, length=length)


def test_memory_region_end_and_overlap() -> None:
    a = _region("bootloader", RegionKind.BOOTLOADER, 0x3C000, 0x4000)
    b = _region("firmware", RegionKind.FIRMWARE, 0x18000, 0x3400)
    assert a.end == 0x40000
    assert not a.overlaps(b)

    overlapping = _region("firmware2", RegionKind.FIRMWARE, 0x3D000, 0x1000)
    assert a.overlaps(overlapping)


def test_memory_region_rejects_zero_length() -> None:
    with pytest.raises(ValidationError):
        _region("bad", RegionKind.FIRMWARE, 0, 0)


def test_target_rejects_overlapping_regions() -> None:
    with pytest.raises(ValidationError, match="overlapping regions"):
        Target(
            id="nrf51822-xiaomi",
            mcu=_mcu(),
            regions=(
                _region("bootloader", RegionKind.BOOTLOADER, 0x3C000, 0x4000),
                _region("userdata", RegionKind.USERDATA, 0x3B400, 0x1000),  # overlaps
            ),
        )


def test_target_rejects_duplicate_region_names() -> None:
    with pytest.raises(ValidationError, match="duplicate region names"):
        Target(
            id="nrf51822-xiaomi",
            mcu=_mcu(),
            regions=(
                _region("firmware", RegionKind.FIRMWARE, 0x18000, 0x1000),
                _region("firmware", RegionKind.FIRMWARE, 0x30000, 0x1000),
            ),
        )


def test_target_rejects_empty_regions() -> None:
    with pytest.raises(ValidationError):
        Target(id="empty", mcu=_mcu(), regions=())


def _target() -> Target:
    return Target(
        id="nrf51822-xiaomi",
        mcu=_mcu(),
        regions=(
            _region("bootloader", RegionKind.BOOTLOADER, 0x3C000, 0x4000),
            _region("firmware", RegionKind.FIRMWARE, 0x18000, 0x3400),
            _region("userdata", RegionKind.USERDATA, 0x3B400, 0x400),
            _region("uicr", RegionKind.UICR, 0x10001000, 0x400),
        ),
    )


def _profile(**overrides: object) -> ScooterProfile:
    defaults: dict[str, object] = {
        "model_id": "xiaomi-m365",
        "display_name": "Xiaomi M365",
        "manufacturer": "Xiaomi",
        "targets": (_target(),),
        "support_status": SupportStatus.EXPERIMENTAL,
        "capabilities": (
            CapabilityStatus(capability=Capability.BACKUP, status=SupportStatus.TESTED),
        ),
        "adapter_constraints": (
            AdapterConstraint(adapter=AdapterKind.RASPBERRY_PI_GPIO, status=SupportStatus.TESTED),
        ),
    }
    defaults.update(overrides)
    return ScooterProfile(**defaults)  # type: ignore[arg-type]


def test_profile_valid_round_trip() -> None:
    profile = _profile()
    assert profile.capability_status(Capability.BACKUP) == SupportStatus.TESTED
    assert profile.capability_status(Capability.ERASE) == SupportStatus.UNKNOWN


def test_profile_rejects_duplicate_capabilities() -> None:
    with pytest.raises(ValidationError, match="same capability more than once"):
        _profile(
            capabilities=(
                CapabilityStatus(capability=Capability.BACKUP, status=SupportStatus.TESTED),
                CapabilityStatus(capability=Capability.BACKUP, status=SupportStatus.UNSUPPORTED),
            )
        )


def test_profile_rejects_duplicate_target_ids() -> None:
    with pytest.raises(ValidationError, match="duplicate target ids"):
        _profile(targets=(_target(), _target()))


def test_profile_rejects_self_referential_alias() -> None:
    with pytest.raises(ValidationError, match="lists its own model_id as an alias"):
        _profile(aliases=("xiaomi-m365",))


def test_profile_rejects_artifact_constraint_with_unknown_target() -> None:
    with pytest.raises(ValidationError, match="unknown target_id"):
        _profile(
            artifact_constraints=(
                ArtifactConstraint(target_id="does-not-exist", region_name="firmware"),
            )
        )


def test_profile_rejects_artifact_constraint_with_unknown_region() -> None:
    with pytest.raises(ValidationError, match="unknown region"):
        _profile(
            artifact_constraints=(
                ArtifactConstraint(target_id="nrf51822-xiaomi", region_name="does-not-exist"),
            )
        )


def test_profile_rejects_serial_rule_with_unknown_region() -> None:
    with pytest.raises(ValidationError, match="unknown region"):
        _profile(
            serial_number_rule=SerialNumberRule(
                target_id="nrf51822-xiaomi", region="does-not-exist", offset=8, length=13
            )
        )


def test_profile_rejects_serial_rule_with_unknown_target() -> None:
    with pytest.raises(ValidationError, match="unknown target_id"):
        _profile(
            serial_number_rule=SerialNumberRule(
                target_id="does-not-exist", region="userdata", offset=8, length=13
            )
        )


def test_profile_rejects_invalid_model_id_slug() -> None:
    with pytest.raises(ValidationError, match="kebab-case"):
        _profile(model_id="Xiaomi_M365")


def _artifact(**overrides: object) -> FirmwareArtifact:
    defaults: dict[str, object] = {
        "artifact_id": "xiaomi-m365-firmware-1.2.3",
        "origin": "builtin",
        "version": "1.2.3",
        "compatible_model_ids": ("xiaomi-m365",),
        "compatible_target_ids": ("nrf51822-xiaomi",),
        "region_kind": RegionKind.FIRMWARE,
        "size_bytes": 4096,
        "sha256": "a" * 64,
        "license": "proprietary",
        "support_status": SupportStatus.EXPERIMENTAL,
    }
    defaults.update(overrides)
    return FirmwareArtifact(**defaults)  # type: ignore[arg-type]


def test_artifact_valid_round_trip() -> None:
    artifact = _artifact()
    assert artifact.semantic_version.core == (1, 2, 3)


def test_artifact_rejects_bad_sha256() -> None:
    with pytest.raises(ValidationError, match="sha256"):
        _artifact(sha256="not-hex")


def test_artifact_rejects_bad_version() -> None:
    with pytest.raises(ValidationError):
        _artifact(version="not-a-version")


def test_artifact_rejects_zero_size() -> None:
    with pytest.raises(ValidationError):
        _artifact(size_bytes=0)


def test_artifact_rejects_empty_compatibility() -> None:
    with pytest.raises(ValidationError):
        _artifact(compatible_model_ids=())


def test_userdata_layout_valid() -> None:
    layout = UserDataLayout(
        layout_id="nrf51-ble-userdata",
        total_length=23,
        magic="55aa",
        magic_offset=0,
        fields=(
            UserDataFieldSpec(name="magic", offset=0, length=2, kind="bytes"),
            UserDataFieldSpec(name="serial", offset=8, length=13, kind="ascii"),
        ),
    )
    assert layout.fields[1].end == 21


def test_userdata_layout_rejects_out_of_bounds_field() -> None:
    with pytest.raises(ValidationError, match="exceeds total_length"):
        UserDataLayout(
            layout_id="bad",
            total_length=10,
            fields=(UserDataFieldSpec(name="serial", offset=8, length=13, kind="ascii"),),
        )


def test_userdata_layout_rejects_overlapping_fields() -> None:
    with pytest.raises(ValidationError, match="overlap"):
        UserDataLayout(
            layout_id="bad",
            total_length=30,
            fields=(
                UserDataFieldSpec(name="a", offset=0, length=10, kind="bytes"),
                UserDataFieldSpec(name="b", offset=5, length=10, kind="bytes"),
            ),
        )


def test_userdata_layout_rejects_magic_without_offset() -> None:
    with pytest.raises(ValidationError, match="magic_offset"):
        UserDataLayout(
            layout_id="bad",
            total_length=10,
            magic="55aa",
            fields=(),
        )
