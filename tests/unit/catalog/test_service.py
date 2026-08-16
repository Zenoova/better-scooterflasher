from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from scooterflasher.catalog.errors import AllMirrorsFailedError, DownloadError, UnknownFirmwareError
from scooterflasher.catalog.service import CatalogService
from scooterflasher.domain.enums import FirmwareKind

MODEL_YAML = """
model_id: xiaomi-m365
name: Xiaomi Mi Electric Scooter (M365)
versions:
  - kind: drv
    version: "1.0.0"
    urls: ["{primary}", "{secondary}"]
    sha256: "{sha}"
"""


def _service_with_entry(
    tmp_path: Path, *, primary: str, secondary: str = "https://example.invalid/unused.bin", sha: str
) -> CatalogService:
    entries_root = tmp_path / "entries"
    entries_root.mkdir()
    (entries_root / "m365.yaml").write_text(
        MODEL_YAML.format(primary=primary, secondary=secondary, sha=sha)
    )
    return CatalogService(cache_base=tmp_path / "cache", entries_root=entries_root)


def test_load_all_returns_empty_when_no_entries(tmp_path: Path) -> None:
    service = CatalogService(cache_base=tmp_path / "cache", entries_root=tmp_path / "empty")
    assert service.load_all() == {}


def test_find_returns_matching_entry(tmp_path: Path) -> None:
    data = b"\x01" * 16
    digest = hashlib.sha256(data).hexdigest()
    service = _service_with_entry(tmp_path, primary="https://example.invalid/a.bin", sha=digest)

    entry = service.find("xiaomi-m365", FirmwareKind.DRV, "1.0.0")
    assert entry.version == "1.0.0"


def test_find_unknown_model_raises() -> None:
    service = CatalogService(cache_base=Path("/tmp/unused-cache"))
    with pytest.raises(UnknownFirmwareError):
        service.find("not-a-real-model", FirmwareKind.DRV, "1.0.0")


def test_find_unknown_version_raises(tmp_path: Path) -> None:
    service = _service_with_entry(tmp_path, primary="https://example.invalid/a.bin", sha="a" * 64)
    with pytest.raises(UnknownFirmwareError):
        service.find("xiaomi-m365", FirmwareKind.DRV, "9.9.9")


def test_download_verifies_checksum_and_caches(tmp_path: Path) -> None:
    data = b"\xaa\xbb\xcc\xdd" * 4
    digest = hashlib.sha256(data).hexdigest()
    service = _service_with_entry(tmp_path, primary="https://example.invalid/a.bin", sha=digest)

    dest = service.download("xiaomi-m365", FirmwareKind.DRV, "1.0.0", fetch=lambda _url: data)

    assert dest.exists()
    assert dest.read_bytes() == data


def test_download_returns_cached_file_without_fetching_again(tmp_path: Path) -> None:
    data = b"\x01" * 8
    digest = hashlib.sha256(data).hexdigest()
    service = _service_with_entry(tmp_path, primary="https://example.invalid/a.bin", sha=digest)

    calls: list[str] = []

    def fetch(url: str) -> bytes:
        calls.append(url)
        return data

    service.download("xiaomi-m365", FirmwareKind.DRV, "1.0.0", fetch=fetch)
    service.download("xiaomi-m365", FirmwareKind.DRV, "1.0.0", fetch=fetch)

    assert len(calls) == 1  # second call hit the cache


def test_download_rejects_checksum_mismatch_and_falls_through_mirrors(tmp_path: Path) -> None:
    real_data = b"\x01" * 16
    wrong_digest = hashlib.sha256(b"different").hexdigest()
    service = _service_with_entry(
        tmp_path,
        primary="https://example.invalid/a.bin",
        secondary="https://example.invalid/b.bin",
        sha=wrong_digest,
    )

    with pytest.raises(AllMirrorsFailedError, match="sha256"):
        service.download("xiaomi-m365", FirmwareKind.DRV, "1.0.0", fetch=lambda _url: real_data)


def test_download_falls_back_to_second_mirror_on_transport_failure(tmp_path: Path) -> None:
    data = b"\x02" * 16
    digest = hashlib.sha256(data).hexdigest()
    service = _service_with_entry(
        tmp_path,
        primary="https://example.invalid/broken.bin",
        secondary="https://example.invalid/ok.bin",
        sha=digest,
    )

    def fetch(url: str) -> bytes:
        if url.endswith("broken.bin"):
            raise DownloadError("simulated network failure")
        return data

    dest = service.download("xiaomi-m365", FirmwareKind.DRV, "1.0.0", fetch=fetch)
    assert dest.read_bytes() == data


def test_download_without_sha256_still_downloads(tmp_path: Path) -> None:
    entries_root = tmp_path / "entries"
    entries_root.mkdir()
    (entries_root / "m365.yaml").write_text("""
model_id: xiaomi-m365
name: Test
versions:
  - kind: drv
    version: "1.0.0"
    urls: ["https://example.invalid/a.bin"]
""")
    service = CatalogService(cache_base=tmp_path / "cache", entries_root=entries_root)
    dest = service.download("xiaomi-m365", FirmwareKind.DRV, "1.0.0", fetch=lambda _url: b"\x01")
    assert dest.read_bytes() == b"\x01"
