"""Read a target's persisted ESC userdata (serial number, total mileage,
activation state, UID) from a connected device, and build a WriteRequest
that patches serial/mileage/activation changes into an existing (or
blank) userdata blob.

V1 read this from a full RAM dump (``parse_userdata_esc_ram``) and wrote
it by always regenerating the block from scratch
(``generate_userdata_esc``, discarding anything it didn't itself set).
V2 reads the same information straight out of the target's ``userdata``
region, and *preserves* every field a patch doesn't touch rather than
regenerating - ``userdata.esc.serialize()`` only overwrites the fields
it's given. Both directions share ``profile.serial_number_rule`` as the
single source of truth for *where* these fields live, so read and write
never disagree about offsets.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from scooterflasher.backend.base import ProgrammingBackend
from scooterflasher.domain.models import MemoryRegion, ScooterProfile, SerialNumberRule, Target
from scooterflasher.flashops.plan import WriteRequest
from scooterflasher.userdata import esc
from scooterflasher.userdata.errors import InvalidFieldError, UserDataError


class UserDataUnavailableError(Exception):
    """The current target has no accessible ESC userdata: no
    serial_number_rule for it, a region size that doesn't match the ESC
    layout, or a decode failure (missing magic, truncated data, etc.)."""


@dataclass(frozen=True)
class _ResolvedRule:
    rule: SerialNumberRule
    region: MemoryRegion


def _resolve_esc_userdata_region(profile: ScooterProfile, target: Target) -> _ResolvedRule:
    rule = profile.serial_number_rule
    if rule is None or rule.target_id != target.id:
        raise UserDataUnavailableError(
            f"{profile.model_id!r} has no serial-number rule for target {target.id!r}"
        )
    try:
        # ScooterProfile already validates that a serial_number_rule's
        # region exists on its target_id, so this branch is unreachable
        # through a validly-constructed profile - kept as a defensive
        # guard rather than trusting that invariant to hold forever.
        region = target.region(rule.region)
    except KeyError as exc:
        raise UserDataUnavailableError(
            f"target {target.id!r} has no region named {rule.region!r}"
        ) from exc
    if region.length != esc.USERDATA_LENGTH:
        raise UserDataUnavailableError(
            f"region {rule.region!r} is {region.length} bytes, not the "
            f"{esc.USERDATA_LENGTH}-byte layout userdata.esc understands"
        )
    return _ResolvedRule(rule=rule, region=region)


def read_esc_userdata(
    backend: ProgrammingBackend, profile: ScooterProfile, target: Target
) -> esc.EscUserData:
    resolved = _resolve_esc_userdata_region(profile, target)
    blob = backend.read_memory(target, resolved.region)
    try:
        return esc.parse(blob, sn_offset=resolved.rule.offset, sn_length=resolved.rule.length)
    except UserDataError as exc:
        raise UserDataUnavailableError(str(exc)) from exc


def build_esc_userdata_patch(
    profile: ScooterProfile,
    target: Target,
    *,
    base: bytes,
    serial: str | None,
    mileage_km: float | None,
    activated: bool | None,
) -> WriteRequest:
    """Return a WriteRequest patching ``base`` (an existing 1023-byte ESC
    userdata blob, or ``userdata.esc.create_blank()`` when there's
    nothing to preserve) with the given field changes. Every byte of
    ``base`` outside the changed fields is preserved unchanged.

    Validates ``serial`` against ``profile.serial_number_rule.pattern``
    when the rule sets one - V1 rejected a malformed serial (wrong
    length/format per brand) before ever touching hardware; V2 modeled
    that same per-profile pattern in the registry but never enforced it
    until now.
    """
    resolved = _resolve_esc_userdata_region(profile, target)
    try:
        if (
            serial is not None
            and resolved.rule.pattern is not None
            and re.fullmatch(resolved.rule.pattern, serial) is None
        ):
            raise InvalidFieldError(
                f"serial {serial!r} does not match the expected format "
                f"{resolved.rule.pattern!r} for {profile.model_id!r}"
            )
        patched = esc.serialize(
            base,
            sn_offset=resolved.rule.offset,
            sn_length=resolved.rule.length,
            serial=serial,
            mileage_km=mileage_km,
            activated=activated,
        )
    except UserDataError as exc:
        raise UserDataUnavailableError(str(exc)) from exc

    return WriteRequest(
        region_name=resolved.rule.region,
        data=patched,
        artifact_id="userdata-patch",
    )
