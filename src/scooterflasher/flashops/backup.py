"""Write timestamped, hashed backups of readable target memory.

Each backup is written to a fresh temporary directory and only renamed into
its final, timestamped location once every region file and the manifest
have been written successfully — so a crash mid-backup can never leave a
partial backup at the expected path.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path


@dataclass(frozen=True)
class BackupManifest:
    model_id: str
    target_id: str
    created_at: str
    regions: dict[str, str]  # region name -> sha256 hex digest

    def as_dict(self) -> dict[str, object]:
        return {
            "model_id": self.model_id,
            "target_id": self.target_id,
            "created_at": self.created_at,
            "regions": self.regions,
        }


def write_backup(
    backup_root: Path,
    model_id: str,
    target_id: str,
    region_data: dict[str, bytes],
) -> tuple[Path, BackupManifest]:
    backup_root.mkdir(parents=True, exist_ok=True)
    created_at = datetime.now(UTC)
    timestamp = created_at.strftime("%Y%m%dT%H%M%SZ")
    # A short uuid suffix guarantees uniqueness even for two backups of the
    # same target within the same wall-clock second.
    unique_suffix = uuid.uuid4().hex[:8]
    final_dir = backup_root / f"{timestamp}-{model_id}-{target_id}-{unique_suffix}"

    tmp_dir = backup_root / f".tmp-{unique_suffix}"
    tmp_dir.mkdir()

    hashes: dict[str, str] = {}
    for region_name, data in region_data.items():
        (tmp_dir / f"{region_name}.bin").write_bytes(data)
        hashes[region_name] = hashlib.sha256(data).hexdigest()

    manifest = BackupManifest(
        model_id=model_id,
        target_id=target_id,
        created_at=created_at.isoformat(),
        regions=hashes,
    )
    (tmp_dir / "manifest.json").write_text(json.dumps(manifest.as_dict(), indent=2))

    tmp_dir.rename(final_dir)
    return final_dir, manifest


def read_backup(backup_dir: Path) -> tuple[BackupManifest, dict[str, bytes]]:
    manifest_data = json.loads((backup_dir / "manifest.json").read_text())
    manifest = BackupManifest(
        model_id=manifest_data["model_id"],
        target_id=manifest_data["target_id"],
        created_at=manifest_data["created_at"],
        regions=manifest_data["regions"],
    )
    region_data: dict[str, bytes] = {}
    for region_name, expected_hash in manifest.regions.items():
        data = (backup_dir / f"{region_name}.bin").read_bytes()
        actual_hash = hashlib.sha256(data).hexdigest()
        if actual_hash != expected_hash:
            raise ValueError(
                f"backup {backup_dir} region {region_name!r} hash mismatch: "
                f"expected {expected_hash}, got {actual_hash} (corrupted backup?)"
            )
        region_data[region_name] = data
    return manifest, region_data
