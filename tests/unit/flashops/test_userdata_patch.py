"""FlashOperation's userdata patch: serial_number/activation/mileage_km
options actually land in a real WriteRequest for the userdata region,
preserving whatever else was already there - end to end against
FakeBackend, no hardware involved.

Uses its own ESC-shaped profile/target (1023-byte userdata region with a
serial_number_rule) rather than the shared conftest fixture, whose
userdata region is deliberately a different size for unrelated plan
tests (see test_plan.py) and carries no serial_number_rule.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scooterflasher.backend.fake import FakeBackend
from scooterflasher.domain.enums import OperationStatus, RegionKind, SupportStatus
from scooterflasher.domain.models import (
    MCUVariant,
    MemoryRegion,
    ScooterProfile,
    SerialNumberRule,
    Target,
)
from scooterflasher.flashops.plan import FlashOptions, WriteRequest, build_plan
from scooterflasher.flashops.state_machine import FlashOperation, FlashOperationFailed
from scooterflasher.flashops.userdata_read import UserDataUnavailableError
from scooterflasher.userdata import esc

EXPERIMENTAL = "experimental_profile:experimental"
SN_OFFSET = 32
SN_LENGTH = 14


def _mcu() -> MCUVariant:
    return MCUVariant(
        name="STM32F103",
        family="STM32F1",
        core="Cortex-M3",
        flash_size_bytes=131072,
        ram_size_bytes=8192,
        page_size_bytes=1024,
    )


def _target() -> Target:
    return Target(
        id="esc",
        mcu=_mcu(),
        regions=(
            MemoryRegion(name="firmware", kind=RegionKind.FIRMWARE, start=0, length=8192),
            MemoryRegion(
                name="userdata", kind=RegionKind.USERDATA, start=8192, length=esc.USERDATA_LENGTH
            ),
        ),
    )


def _rule(target: Target, *, pattern: str | None = None) -> SerialNumberRule:
    return SerialNumberRule(
        target_id=target.id, region="userdata", offset=SN_OFFSET, length=SN_LENGTH, pattern=pattern
    )


def _profile(target: Target, *, rule: SerialNumberRule | None) -> ScooterProfile:
    return ScooterProfile(
        model_id="test-model",
        display_name="Test Model",
        manufacturer="Test",
        targets=(target,),
        support_status=SupportStatus.EXPERIMENTAL,
        serial_number_rule=rule,
    )


def _seeded_backend(
    target: Target, *, serial: str, mileage_km: float, activated: bool
) -> FakeBackend:
    blob = esc.serialize(
        esc.create_blank(),
        sn_offset=SN_OFFSET,
        sn_length=SN_LENGTH,
        serial=serial,
        mileage_km=mileage_km,
        activated=activated,
    )
    backend = FakeBackend()
    backend.write_memory(target, target.region("userdata"), blob)
    return backend


def _read_userdata(backend: FakeBackend, target: Target) -> esc.EscUserData:
    blob = backend.read_memory(target, target.region("userdata"))
    return esc.parse(blob, sn_offset=SN_OFFSET, sn_length=SN_LENGTH)


def _run(
    profile: ScooterProfile,
    target: Target,
    backend: FakeBackend,
    options: FlashOptions,
    tmp_path: Path,
    confirmed: frozenset[str],
):  # noqa: ANN201 - returns OperationReport
    plan = build_plan(profile, target, options)
    op = FlashOperation(
        backend, profile, target, plan, options, backup_root=tmp_path, confirmed=confirmed
    )
    return op.run()


def test_serial_change_preserves_existing_mileage_and_activation(tmp_path: Path) -> None:
    target = _target()
    profile = _profile(target, rule=_rule(target))
    backend = _seeded_backend(target, serial="OLD00000000001", mileage_km=5.0, activated=True)

    options = FlashOptions(serial_number="NEW12345678901")
    report = _run(
        profile,
        target,
        backend,
        options,
        tmp_path,
        frozenset({EXPERIMENTAL, "serial_number_change"}),
    )

    assert report.status == OperationStatus.SUCCEEDED
    result = _read_userdata(backend, target)
    assert result.serial == "NEW12345678901"
    assert result.mileage_km == 5.0
    assert result.activated is True


def test_activation_change_preserves_existing_serial_and_mileage(tmp_path: Path) -> None:
    target = _target()
    profile = _profile(target, rule=_rule(target))
    backend = _seeded_backend(target, serial="KEEP0000000001", mileage_km=7.25, activated=False)

    options = FlashOptions(activation=True)
    report = _run(
        profile,
        target,
        backend,
        options,
        tmp_path,
        frozenset({EXPERIMENTAL, "activation_state_change"}),
    )

    assert report.status == OperationStatus.SUCCEEDED
    result = _read_userdata(backend, target)
    assert result.serial == "KEEP0000000001"
    assert result.mileage_km == 7.25
    assert result.activated is True


def test_mileage_change_patches_on_top_of_explicit_userdata_write(tmp_path: Path) -> None:
    target = _target()
    profile = _profile(target, rule=_rule(target))
    backend = FakeBackend()

    explicit_blob = esc.serialize(
        esc.create_blank(),
        sn_offset=SN_OFFSET,
        sn_length=SN_LENGTH,
        serial="EXPLICIT000001",
        mileage_km=1.0,
        activated=False,
    )
    options = FlashOptions(
        writes=(WriteRequest(region_name="userdata", data=explicit_blob, artifact_id="local:x"),),
        mileage_km=99.9,
    )
    report = _run(
        profile,
        target,
        backend,
        options,
        tmp_path,
        frozenset({EXPERIMENTAL, "mileage_change", "unverified_artifact:local:x"}),
    )

    assert report.status == OperationStatus.SUCCEEDED
    result = _read_userdata(backend, target)
    assert result.serial == "EXPLICIT000001"  # from the explicit write, preserved
    assert result.mileage_km == 99.9  # patched on top
    assert result.activated is False


def test_skip_backup_with_no_existing_write_falls_back_to_blank_with_warning(
    tmp_path: Path,
) -> None:
    target = _target()
    profile = _profile(target, rule=_rule(target))
    backend = FakeBackend()  # never written: default 0xFF-filled, unreadable as ESC data

    options = FlashOptions(serial_number="FRESH000000001", skip_backup=True)
    report = _run(
        profile,
        target,
        backend,
        options,
        tmp_path,
        frozenset({EXPERIMENTAL, "serial_number_change", "skip_backup"}),
    )

    assert report.status == OperationStatus.SUCCEEDED
    result = _read_userdata(backend, target)
    assert result.serial == "FRESH000000001"
    assert result.mileage_km == 0.0
    assert result.activated is False
    assert any("blank block" in w for w in report.warnings)


def test_backup_of_blank_memory_falls_back_to_blank_rather_than_garbage(tmp_path: Path) -> None:
    # backup() reads every region unconditionally, including a never-
    # written/erased one - that captured content has no ESC magic and
    # must not be mistaken for "existing userdata to preserve".
    target = _target()
    profile = _profile(target, rule=_rule(target))
    backend = FakeBackend()  # never written: default 0xFF-filled, no magic

    options = FlashOptions(serial_number="FRESH000000001")  # skip_backup NOT set: backup runs
    report = _run(
        profile,
        target,
        backend,
        options,
        tmp_path,
        frozenset({EXPERIMENTAL, "serial_number_change"}),
    )

    assert report.status == OperationStatus.SUCCEEDED
    result = _read_userdata(backend, target)
    assert result.serial == "FRESH000000001"
    assert any("blank block" in w for w in report.warnings)


def test_userdata_change_without_a_serial_number_rule_fails_clearly(tmp_path: Path) -> None:
    target = _target()
    profile = _profile(target, rule=None)
    backend = FakeBackend()

    options = FlashOptions(serial_number="NEW12345678901")
    with pytest.raises(FlashOperationFailed) as excinfo:
        _run(
            profile,
            target,
            backend,
            options,
            tmp_path,
            frozenset({EXPERIMENTAL, "serial_number_change"}),
        )
    assert isinstance(excinfo.value.cause, UserDataUnavailableError)
    assert "no serial-number rule" in str(excinfo.value.cause)


def test_serial_not_matching_the_profile_pattern_fails_clearly(tmp_path: Path) -> None:
    # Same per-brand serial format the original validated before touching hardware
    # (e.g. Ninebot: 14 uppercase-alnum chars) - now enforced here too.
    target = _target()
    profile = _profile(target, rule=_rule(target, pattern=r"^[A-Z0-9]{14}$"))
    backend = _seeded_backend(target, serial="OLD00000000001", mileage_km=0.0, activated=False)

    options = FlashOptions(serial_number="not-the-right-format")
    with pytest.raises(FlashOperationFailed) as excinfo:
        _run(
            profile,
            target,
            backend,
            options,
            tmp_path,
            frozenset({EXPERIMENTAL, "serial_number_change"}),
        )
    assert "does not match the expected format" in str(excinfo.value.cause)


def test_serial_matching_the_profile_pattern_succeeds(tmp_path: Path) -> None:
    target = _target()
    profile = _profile(target, rule=_rule(target, pattern=r"^[A-Z0-9]{14}$"))
    backend = _seeded_backend(target, serial="OLD00000000001", mileage_km=0.0, activated=False)

    options = FlashOptions(serial_number="N4GSD0000C0001")
    report = _run(
        profile,
        target,
        backend,
        options,
        tmp_path,
        frozenset({EXPERIMENTAL, "serial_number_change"}),
    )

    assert report.status == OperationStatus.SUCCEEDED
    assert _read_userdata(backend, target).serial == "N4GSD0000C0001"


def test_mass_erase_with_userdata_change_keeps_the_patch_not_the_backup(tmp_path: Path) -> None:
    target = _target()
    profile = _profile(target, rule=_rule(target))
    backend = _seeded_backend(target, serial="ORIGINAL000001", mileage_km=3.0, activated=False)

    options = FlashOptions(
        writes=(WriteRequest(region_name="firmware", data=b"\x01" * 10, artifact_id="fw-1"),),
        mass_erase=True,
        serial_number="AFTERERASE0001",
    )
    report = _run(
        profile,
        target,
        backend,
        options,
        tmp_path,
        frozenset({EXPERIMENTAL, "mass_erase", "serial_number_change", "unverified_artifact:fw-1"}),
    )

    assert report.status == OperationStatus.SUCCEEDED
    result = _read_userdata(backend, target)
    # _restore_user_data() must not have overwritten this with the
    # pre-erase backup, since the patch already wrote this region.
    assert result.serial == "AFTERERASE0001"


def test_extract_uid_reads_factory_uid_and_preserves_other_fields(tmp_path: Path) -> None:
    target = _target()
    profile = _profile(target, rule=_rule(target))
    backend = _seeded_backend(target, serial="KEEP0000000001", mileage_km=1.0, activated=True)

    uid_region = MemoryRegion(
        name="factory-uid", kind=RegionKind.OTHER, start=0x1FFFF7E8, length=12, writable=False
    )
    backend.write_memory(target, uid_region, b"\x11" * 12)

    options = FlashOptions(extract_uid=True)
    report = _run(
        profile, target, backend, options, tmp_path, frozenset({EXPERIMENTAL, "uid_extraction"})
    )

    assert report.status == OperationStatus.SUCCEEDED
    result = _read_userdata(backend, target)
    assert result.uid == b"\x11" * 12
    assert result.serial == "KEEP0000000001"
    assert result.mileage_km == 1.0
    assert result.activated is True


def test_extract_uid_combined_with_serial_change(tmp_path: Path) -> None:
    target = _target()
    profile = _profile(target, rule=_rule(target))
    backend = _seeded_backend(target, serial="OLD00000000001", mileage_km=0.0, activated=False)

    uid_region = MemoryRegion(
        name="factory-uid", kind=RegionKind.OTHER, start=0x1FFFF7E8, length=12, writable=False
    )
    backend.write_memory(target, uid_region, b"\x22" * 12)

    options = FlashOptions(extract_uid=True, serial_number="NEW12345678901")
    report = _run(
        profile,
        target,
        backend,
        options,
        tmp_path,
        frozenset({EXPERIMENTAL, "uid_extraction", "serial_number_change"}),
    )

    assert report.status == OperationStatus.SUCCEEDED
    result = _read_userdata(backend, target)
    assert result.uid == b"\x22" * 12
    assert result.serial == "NEW12345678901"
