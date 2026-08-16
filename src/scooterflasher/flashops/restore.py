"""Restore a backup through the exact same state machine and safeguards
used for flashing, rather than a separate, less-audited code path.

A restore is a flash operation whose write payloads come from a backup
manifest instead of catalog artifacts.
"""

from __future__ import annotations

from pathlib import Path

from scooterflasher.domain.models import Target
from scooterflasher.flashops.backup import read_backup
from scooterflasher.flashops.plan import FlashOptions, WriteRequest


def build_restore_options(
    backup_dir: Path,
    target: Target,
    *,
    only_regions: frozenset[str] | None = None,
) -> FlashOptions:
    """Build FlashOptions that write every backed-up region back onto
    ``target``, or only ``only_regions`` when given.

    Raises ValueError if the backup's target_id doesn't match ``target.id``,
    or if ``only_regions`` names a region absent from the backup — restoring
    the wrong backup onto a target is exactly the kind of mistake this
    should fail on rather than silently partially apply.
    """
    manifest, region_data = read_backup(backup_dir)
    if manifest.target_id != target.id:
        raise ValueError(
            f"backup {backup_dir} was taken from target {manifest.target_id!r}, "
            f"not {target.id!r}; refusing to restore it onto a different target"
        )

    if only_regions is not None:
        unknown = only_regions - set(region_data)
        if unknown:
            raise ValueError(f"backup {backup_dir} has no data for region(s) {sorted(unknown)}")
        region_data = {k: v for k, v in region_data.items() if k in only_regions}

    writes = tuple(
        WriteRequest(
            region_name=region_name,
            data=data,
            artifact_id=f"restore:{manifest.created_at}:{region_name}",
        )
        for region_name, data in region_data.items()
    )
    return FlashOptions(writes=writes, mass_erase=False, skip_backup=False)
