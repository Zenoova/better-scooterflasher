from __future__ import annotations

from pathlib import Path

import pytest

from scooterflasher.domain.models import Target
from scooterflasher.flashops.backup import write_backup
from scooterflasher.flashops.restore import build_restore_options


def test_restore_options_include_every_backed_up_region(target: Target, tmp_path: Path) -> None:
    region_data = {r.name: bytes([i]) * r.length for i, r in enumerate(target.regions)}
    backup_dir, _ = write_backup(tmp_path, "test-model", target.id, region_data)

    options = build_restore_options(backup_dir, target)

    assert {w.region_name for w in options.writes} == set(region_data)
    for write in options.writes:
        assert write.data == region_data[write.region_name]
    assert options.mass_erase is False
    assert options.skip_backup is False


def test_restore_rejects_backup_from_a_different_target(target: Target, tmp_path: Path) -> None:
    backup_dir, _ = write_backup(tmp_path, "test-model", "some-other-target", {"firmware": b"\x01"})
    with pytest.raises(ValueError, match="different target"):
        build_restore_options(backup_dir, target)


def test_restore_can_be_scoped_to_a_subset_of_regions(target: Target, tmp_path: Path) -> None:
    region_data = {r.name: bytes([1]) * r.length for r in target.regions}
    backup_dir, _ = write_backup(tmp_path, "test-model", target.id, region_data)

    options = build_restore_options(backup_dir, target, only_regions=frozenset({"firmware"}))

    assert {w.region_name for w in options.writes} == {"firmware"}


def test_restore_rejects_unknown_region_scope(target: Target, tmp_path: Path) -> None:
    region_data = {"firmware": b"\x01" * 10}
    backup_dir, _ = write_backup(tmp_path, "test-model", target.id, region_data)

    with pytest.raises(ValueError, match="no data for region"):
        build_restore_options(backup_dir, target, only_regions=frozenset({"nonexistent"}))
