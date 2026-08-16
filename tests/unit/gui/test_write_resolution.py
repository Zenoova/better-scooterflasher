from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from scooterflasher.catalog.service import CatalogService
from scooterflasher.domain.enums import FirmwareKind, SupportStatus
from scooterflasher.gui.write_resolution import (
    RegionSelection,
    resolve_catalog_write,
    resolve_local_write,
)

MODEL_YAML = """
model_id: xiaomi-m365
name: Xiaomi Mi Electric Scooter (M365)
versions:
  - kind: drv
    version: "1.0.0"
    urls: ["{url}"]
    sha256: "{sha}"
"""


def test_resolve_local_write_reads_file_and_tags_unknown_provenance(tmp_path: Path) -> None:
    firmware_path = tmp_path / "firmware.bin"
    firmware_path.write_bytes(b"\x01\x02\x03")

    write = resolve_local_write("firmware", firmware_path)

    assert write.region_name == "firmware"
    assert write.data == b"\x01\x02\x03"
    assert write.artifact_id == f"local:{firmware_path}"
    assert write.artifact_support_status == SupportStatus.UNKNOWN


def test_resolve_catalog_write_downloads_and_tags_experimental(tmp_path: Path) -> None:
    data = b"\x01" * 8
    digest = hashlib.sha256(data).hexdigest()

    entries_root = tmp_path / "entries"
    entries_root.mkdir()
    (entries_root / "m365.yaml").write_text(
        MODEL_YAML.format(url="https://example.invalid/a.bin", sha=digest)
    )
    service = CatalogService(cache_base=tmp_path / "cache", entries_root=entries_root)

    write = resolve_catalog_write(
        "firmware", "xiaomi-m365", FirmwareKind.DRV, "1.0.0", service, fetch=lambda _url: data
    )

    assert write.region_name == "firmware"
    assert write.data == data
    assert write.artifact_id == "xiaomi-m365:drv:1.0.0"
    assert write.artifact_support_status == SupportStatus.EXPERIMENTAL


def test_region_selection_resolve_local(tmp_path: Path) -> None:
    firmware_path = tmp_path / "firmware.bin"
    firmware_path.write_bytes(b"\xaa\xbb")
    selection = RegionSelection("firmware", local_path=firmware_path)

    write = selection.resolve("xiaomi-m365", CatalogService(cache_base=tmp_path / "cache"))
    assert write.data == b"\xaa\xbb"
    assert write.artifact_support_status == SupportStatus.UNKNOWN


def test_region_selection_resolve_catalog(tmp_path: Path) -> None:
    data = b"\x02" * 4
    digest = hashlib.sha256(data).hexdigest()
    entries_root = tmp_path / "entries"
    entries_root.mkdir()
    (entries_root / "m365.yaml").write_text(
        MODEL_YAML.format(url="https://example.invalid/a.bin", sha=digest)
    )
    service = CatalogService(cache_base=tmp_path / "cache", entries_root=entries_root)
    selection = RegionSelection("firmware", catalog_kind=FirmwareKind.DRV, catalog_version="1.0.0")

    write = selection.resolve("xiaomi-m365", service, fetch=lambda _url: data)
    assert write.data == data
    assert write.artifact_support_status == SupportStatus.EXPERIMENTAL


def test_region_selection_resolve_raises_when_incomplete(tmp_path: Path) -> None:
    selection = RegionSelection("firmware")
    with pytest.raises(ValueError, match="incomplete"):
        selection.resolve("xiaomi-m365", CatalogService(cache_base=tmp_path / "cache"))
