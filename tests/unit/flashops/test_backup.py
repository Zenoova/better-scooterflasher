from __future__ import annotations

from pathlib import Path

import pytest

from scooterflasher.flashops.backup import read_backup, write_backup


def test_write_then_read_backup_round_trips(tmp_path: Path) -> None:
    region_data = {"firmware": b"\x01\x02\x03", "userdata": b"\xff" * 16}
    backup_dir, manifest = write_backup(tmp_path, "test-model", "test-target", region_data)

    assert backup_dir.exists()
    assert manifest.model_id == "test-model"
    assert set(manifest.regions) == {"firmware", "userdata"}

    read_manifest, read_data = read_backup(backup_dir)
    assert read_manifest.regions == manifest.regions
    assert read_data == region_data


def test_backup_directory_name_is_timestamped_and_unique(tmp_path: Path) -> None:
    dir1, _ = write_backup(tmp_path, "m", "t", {"firmware": b"\x01"})
    dir2, _ = write_backup(tmp_path, "m", "t", {"firmware": b"\x02"})
    assert dir1 != dir2


def test_no_partial_backup_left_behind_on_disk_listing(tmp_path: Path) -> None:
    write_backup(tmp_path, "m", "t", {"firmware": b"\x01"})
    entries = list(tmp_path.iterdir())
    assert all(not e.name.startswith(".tmp-") for e in entries)


def test_read_backup_detects_corruption(tmp_path: Path) -> None:
    backup_dir, _manifest = write_backup(tmp_path, "m", "t", {"firmware": b"\x01\x02\x03"})
    (backup_dir / "firmware.bin").write_bytes(b"\xde\xad\xbe\xef")  # corrupt after the fact

    with pytest.raises(ValueError, match="hash mismatch"):
        read_backup(backup_dir)
