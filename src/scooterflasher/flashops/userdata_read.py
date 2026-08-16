"""Read and decode a target's persisted ESC userdata (serial number,
total mileage, activation state, UID) from a connected device.

V1 did this from a full RAM dump (``parse_userdata_esc_ram``); V2 reads
the same information straight out of the target's ``userdata`` region
instead, since that region already holds exactly the persisted blob
``userdata.esc`` decodes. Reuses ``profile.serial_number_rule`` - already
the single source of truth for *where* the serial number lives, shared
with the write path - so the field offsets are never duplicated here.
"""

from __future__ import annotations

from scooterflasher.backend.base import ProgrammingBackend
from scooterflasher.domain.models import ScooterProfile, Target
from scooterflasher.userdata import esc
from scooterflasher.userdata.errors import UserDataError


class UserDataUnavailableError(Exception):
    """The current target has no readable ESC userdata: no
    serial_number_rule for it, a region size that doesn't match the ESC
    layout, or a decode failure (missing magic, truncated data, etc.)."""


def read_esc_userdata(
    backend: ProgrammingBackend, profile: ScooterProfile, target: Target
) -> esc.EscUserData:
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
    blob = backend.read_memory(target, region)
    try:
        return esc.parse(blob, sn_offset=rule.offset, sn_length=rule.length)
    except UserDataError as exc:
        raise UserDataUnavailableError(str(exc)) from exc
