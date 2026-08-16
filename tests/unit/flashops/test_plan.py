from __future__ import annotations

import pytest

from scooterflasher.domain.enums import SupportStatus
from scooterflasher.domain.models import ScooterProfile, Target
from scooterflasher.flashops.plan import FlashOptions, PlanError, WriteRequest, build_plan


def test_plan_for_no_writes_has_no_confirmations_besides_experimental(
    profile: ScooterProfile, target: Target
) -> None:
    plan = build_plan(profile, target, FlashOptions())
    assert plan.backup_required is True
    assert any(c.startswith("experimental_profile") for c in plan.confirmations_required)


def test_plan_rejects_write_to_unknown_region(profile: ScooterProfile, target: Target) -> None:
    options = FlashOptions(writes=(WriteRequest(region_name="does-not-exist", data=b"\x00"),))
    with pytest.raises(PlanError, match="no region named"):
        build_plan(profile, target, options)


def test_plan_rejects_oversized_write_for_region(profile: ScooterProfile, target: Target) -> None:
    options = FlashOptions(
        writes=(WriteRequest(region_name="userdata", data=bytes(2000)),)  # region is 1024 bytes
    )
    with pytest.raises(PlanError, match="exceeds"):
        build_plan(profile, target, options)


def test_plan_rejects_write_exceeding_artifact_constraint(
    profile: ScooterProfile, target: Target
) -> None:
    # firmware region is 8192 bytes but the profile's artifact_constraint caps it at 4096.
    options = FlashOptions(writes=(WriteRequest(region_name="firmware", data=bytes(5000)),))
    with pytest.raises(PlanError, match="max_size_bytes"):
        build_plan(profile, target, options)


def test_plan_happy_path_produces_erase_write_verify_items(
    profile: ScooterProfile, target: Target
) -> None:
    options = FlashOptions(
        writes=(WriteRequest(region_name="firmware", data=b"\x01" * 100, artifact_id="fw-1"),)
    )
    plan = build_plan(profile, target, options)
    actions = [(i.region_name, i.action) for i in plan.items]
    assert ("firmware", "erase") in actions
    assert ("firmware", "write") in actions
    assert ("firmware", "verify") in actions
    # userdata isn't written, so it should show up as preserved
    assert ("userdata", "preserve") in actions


def test_mass_erase_produces_single_erase_item_and_requires_confirmation(
    profile: ScooterProfile, target: Target
) -> None:
    options = FlashOptions(mass_erase=True)
    plan = build_plan(profile, target, options)
    assert ("*", "erase") in [(i.region_name, i.action) for i in plan.items]
    assert "mass_erase" in plan.confirmations_required


def test_skip_backup_requires_confirmation_and_sets_backup_required_false(
    profile: ScooterProfile, target: Target
) -> None:
    options = FlashOptions(skip_backup=True)
    plan = build_plan(profile, target, options)
    assert plan.backup_required is False
    assert "skip_backup" in plan.confirmations_required


def test_serial_activation_mileage_changes_require_confirmation(
    profile: ScooterProfile, target: Target
) -> None:
    options = FlashOptions(serial_number="12345/00000000", activation=True, mileage_km=42.0)
    plan = build_plan(profile, target, options)
    assert "serial_number_change" in plan.confirmations_required
    assert "activation_state_change" in plan.confirmations_required
    assert "mileage_change" in plan.confirmations_required


def test_extract_uid_requires_confirmation(profile: ScooterProfile, target: Target) -> None:
    options = FlashOptions(extract_uid=True)
    plan = build_plan(profile, target, options)
    assert "uid_extraction" in plan.confirmations_required


def test_unverified_artifact_requires_confirmation(profile: ScooterProfile, target: Target) -> None:
    options = FlashOptions(
        writes=(
            WriteRequest(
                region_name="firmware",
                data=b"\x01" * 10,
                artifact_id="community-fw",
                artifact_support_status=SupportStatus.UNKNOWN,
            ),
        )
    )
    plan = build_plan(profile, target, options)
    assert "unverified_artifact:community-fw" in plan.confirmations_required


def test_tested_artifact_does_not_require_confirmation(
    profile: ScooterProfile, target: Target
) -> None:
    options = FlashOptions(
        writes=(
            WriteRequest(
                region_name="firmware",
                data=b"\x01" * 10,
                artifact_id="official-fw",
                artifact_support_status=SupportStatus.TESTED,
            ),
        )
    )
    plan = build_plan(profile, target, options)
    assert not any(c.startswith("unverified_artifact") for c in plan.confirmations_required)


def test_plan_as_dict_is_json_serializable(profile: ScooterProfile, target: Target) -> None:
    import json

    plan = build_plan(profile, target, FlashOptions())
    json.dumps(plan.as_dict())  # must not raise
