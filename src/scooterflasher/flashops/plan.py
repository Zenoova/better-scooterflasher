"""Build a human- and machine-readable flash plan without touching hardware.

Every structural problem an artifact could have — writing into a region
that doesn't exist, a write bigger than its region or an artifact-constraint
limit — must fail here, before anything destructive runs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from scooterflasher.domain.enums import RegionKind, SupportStatus
from scooterflasher.domain.models import ScooterProfile, Target

PlanAction = Literal["erase", "write", "verify", "preserve"]


class PlanError(Exception):
    """A write request is structurally invalid for the given target/profile."""


@dataclass(frozen=True)
class WriteRequest:
    region_name: str
    data: bytes
    artifact_id: str | None = None
    artifact_support_status: SupportStatus | None = None


@dataclass(frozen=True)
class FlashOptions:
    writes: tuple[WriteRequest, ...] = ()
    mass_erase: bool = False
    skip_backup: bool = False
    force_hardware_mismatch: bool = False
    serial_number: str | None = None
    activation: bool | None = None
    mileage_km: float | None = None
    extract_uid: bool = False


@dataclass(frozen=True)
class FlashPlanItem:
    region_name: str
    action: PlanAction
    size_bytes: int | None = None
    artifact_id: str | None = None


@dataclass(frozen=True)
class FlashPlan:
    model_id: str
    target_id: str
    items: tuple[FlashPlanItem, ...]
    backup_required: bool
    confirmations_required: tuple[str, ...] = field(default_factory=tuple)
    warnings: tuple[str, ...] = field(default_factory=tuple)

    def as_dict(self) -> dict[str, object]:
        return {
            "model_id": self.model_id,
            "target_id": self.target_id,
            "backup_required": self.backup_required,
            "confirmations_required": list(self.confirmations_required),
            "warnings": list(self.warnings),
            "items": [
                {
                    "region_name": i.region_name,
                    "action": i.action,
                    "size_bytes": i.size_bytes,
                    "artifact_id": i.artifact_id,
                }
                for i in self.items
            ],
        }


def build_plan(profile: ScooterProfile, target: Target, options: FlashOptions) -> FlashPlan:
    write_region_names = {w.region_name for w in options.writes}
    artifact_constraints = {
        (ac.target_id, ac.region_name): ac for ac in profile.artifact_constraints
    }

    for write in options.writes:
        try:
            region = target.region(write.region_name)
        except KeyError as exc:
            raise PlanError(
                f"target {target.id!r} has no region named {write.region_name!r}"
            ) from exc
        if len(write.data) > region.length:
            raise PlanError(
                f"write to {write.region_name!r} is {len(write.data)} bytes, "
                f"which exceeds the region's {region.length} bytes"
            )
        constraint = artifact_constraints.get((target.id, write.region_name))
        if (
            constraint
            and constraint.max_size_bytes is not None
            and len(write.data) > constraint.max_size_bytes
        ):
            raise PlanError(
                f"write to {write.region_name!r} is {len(write.data)} bytes, "
                f"which exceeds the profile's max_size_bytes="
                f"{constraint.max_size_bytes} constraint"
            )

    items: list[FlashPlanItem] = []
    confirmations: list[str] = []
    warnings: list[str] = []

    if options.mass_erase:
        items.append(FlashPlanItem(region_name="*", action="erase"))
        confirmations.append("mass_erase")
    else:
        for write in options.writes:
            items.append(FlashPlanItem(region_name=write.region_name, action="erase"))

    for write in options.writes:
        items.append(
            FlashPlanItem(
                region_name=write.region_name,
                action="write",
                size_bytes=len(write.data),
                artifact_id=write.artifact_id,
            )
        )
        items.append(
            FlashPlanItem(
                region_name=write.region_name,
                action="verify",
                size_bytes=len(write.data),
                artifact_id=write.artifact_id,
            )
        )
        if (
            write.artifact_support_status is not None
            and write.artifact_support_status != SupportStatus.TESTED
        ):
            confirmations.append(f"unverified_artifact:{write.artifact_id or write.region_name}")

    for region in target.regions:
        if region.kind == RegionKind.USERDATA and region.name not in write_region_names:
            items.append(FlashPlanItem(region_name=region.name, action="preserve"))

    if options.skip_backup:
        confirmations.append("skip_backup")
    if options.force_hardware_mismatch:
        confirmations.append("forced_hardware_mismatch")
    if options.serial_number is not None:
        confirmations.append("serial_number_change")
    if options.activation is not None:
        confirmations.append("activation_state_change")
    if options.mileage_km is not None:
        confirmations.append("mileage_change")
    if options.extract_uid:
        confirmations.append("uid_extraction")
    if profile.support_status != SupportStatus.TESTED:
        confirmations.append(f"experimental_profile:{profile.support_status.value}")
        warnings.append(
            f"profile {profile.model_id!r} is {profile.support_status.value}, "
            "not tested against real hardware"
        )

    return FlashPlan(
        model_id=profile.model_id,
        target_id=target.id,
        items=tuple(items),
        backup_required=not options.skip_backup,
        confirmations_required=tuple(dict.fromkeys(confirmations)),
        warnings=tuple(warnings),
    )
