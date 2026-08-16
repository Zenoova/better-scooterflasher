from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scooterflasher.catalog.errors import AllMirrorsFailedError, ArtifactNotCachedError
from scooterflasher.catalog.index import CatalogEntry
from scooterflasher.catalog.models import CatalogSourceConfig
from scooterflasher.catalog.service import CatalogService
from scooterflasher.domain.enums import RegionKind, SupportStatus
from scooterflasher.domain.models import FirmwareArtifact


def _write_local_source(directory: Path, artifact_id: str, data: bytes) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "fw.bin").write_bytes(data)
    index = {
        "artifacts": [
            {
                "artifact_id": artifact_id,
                "version": "1.0.0",
                "compatible_model_ids": ["test-model"],
                "compatible_target_ids": ["test-target"],
                "region_kind": "firmware",
                "size_bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "license": "unknown",
                "support_status": "experimental",
                "file": "fw.bin",
            }
        ]
    }
    (directory / "catalog.json").write_text(json.dumps(index))


def test_builtin_only_has_no_artifacts(tmp_path: Path) -> None:
    service = CatalogService(
        sources=[CatalogSourceConfig(name="builtin", kind="builtin", location="", priority=0)],
        cache_base=tmp_path / "cache",
    )
    merged, conflicts = service.load_all()
    assert merged == {}
    assert conflicts == []


def test_local_source_is_merged_in(tmp_path: Path) -> None:
    local_dir = tmp_path / "my-local"
    _write_local_source(local_dir, "fw-a", b"\x01" * 10)
    service = CatalogService(
        sources=[
            CatalogSourceConfig(name="builtin", kind="builtin", location="", priority=0),
            CatalogSourceConfig(name="mine", kind="local", location=str(local_dir), priority=10),
        ],
        cache_base=tmp_path / "cache",
    )
    merged, conflicts = service.load_all()
    assert set(merged) == {"fw-a"}
    assert conflicts == []


def test_higher_priority_source_wins_and_conflict_is_visible(tmp_path: Path) -> None:
    dir_low = tmp_path / "low"
    dir_high = tmp_path / "high"
    _write_local_source(dir_low, "shared-fw", b"\x01" * 10)
    _write_local_source(dir_high, "shared-fw", b"\x02" * 10)  # different bytes -> different sha

    service = CatalogService(
        sources=[
            CatalogSourceConfig(name="low", kind="local", location=str(dir_low), priority=1),
            CatalogSourceConfig(name="high", kind="local", location=str(dir_high), priority=10),
        ],
        cache_base=tmp_path / "cache",
    )
    merged, conflicts = service.load_all()

    assert merged["shared-fw"].source_name == "high"
    assert len(conflicts) == 1
    assert conflicts[0].winning_source == "high"
    assert conflicts[0].losing_sources == ("low",)


def test_disabled_source_is_ignored(tmp_path: Path) -> None:
    local_dir = tmp_path / "disabled-source"
    _write_local_source(local_dir, "fw-a", b"\x01" * 10)
    service = CatalogService(
        sources=[
            CatalogSourceConfig(
                name="mine", kind="local", location=str(local_dir), priority=10, enabled=False
            ),
        ],
        cache_base=tmp_path / "cache",
    )
    merged, _ = service.load_all()
    assert merged == {}


def _entry_with_mirrors(sha256: str, size: int, mirrors: tuple[str, ...]) -> CatalogEntry:
    artifact = FirmwareArtifact(
        artifact_id="remote-fw",
        origin="remote-source",
        version="1.0.0",
        compatible_model_ids=("test-model",),
        compatible_target_ids=("test-target",),
        region_kind=RegionKind.FIRMWARE,
        size_bytes=size,
        sha256=sha256,
        license="unknown",
        support_status=SupportStatus.EXPERIMENTAL,
    )
    return CatalogEntry(
        artifact=artifact, source_name="remote-source", local_path=None, mirrors=mirrors
    )


def test_download_artifact_verifies_checksum_and_caches(tmp_path: Path) -> None:
    data = b"\xaa\xbb\xcc\xdd" * 4
    digest = hashlib.sha256(data).hexdigest()
    entry = _entry_with_mirrors(digest, len(data), ("https://example.invalid/remote-fw.bin",))

    service = CatalogService(sources=[], cache_base=tmp_path / "cache")
    dest = service.download_artifact(entry, fetch=lambda _url: data)

    assert dest.exists()
    assert dest.read_bytes() == data


def test_download_artifact_rejects_checksum_mismatch(tmp_path: Path) -> None:
    real_data = b"\x01" * 16
    wrong_digest = hashlib.sha256(b"different").hexdigest()
    entry = _entry_with_mirrors(wrong_digest, len(real_data), ("https://example.invalid/x.bin",))

    service = CatalogService(sources=[], cache_base=tmp_path / "cache")
    with pytest.raises(AllMirrorsFailedError, match="sha256"):
        service.download_artifact(entry, fetch=lambda _url: real_data)


def test_download_artifact_falls_back_to_second_mirror(tmp_path: Path) -> None:
    data = b"\x01" * 16
    digest = hashlib.sha256(data).hexdigest()
    entry = _entry_with_mirrors(
        digest, len(data), ("https://example.invalid/broken.bin", "https://example.invalid/ok.bin")
    )

    def fetch(url: str) -> bytes:
        if url.endswith("broken.bin"):
            from scooterflasher.catalog.errors import DownloadError

            raise DownloadError("simulated network failure")
        return data

    service = CatalogService(sources=[], cache_base=tmp_path / "cache")
    dest = service.download_artifact(entry, fetch=fetch)
    assert dest.read_bytes() == data


def test_download_artifact_without_mirrors_or_local_path_raises(tmp_path: Path) -> None:
    artifact = FirmwareArtifact(
        artifact_id="nowhere",
        origin="x",
        version="1.0.0",
        compatible_model_ids=("m",),
        compatible_target_ids=("t",),
        region_kind=RegionKind.FIRMWARE,
        size_bytes=1,
        sha256="0" * 64,
        license="unknown",
        support_status=SupportStatus.UNKNOWN,
    )
    entry = CatalogEntry(artifact=artifact, source_name="x", local_path=None, mirrors=())
    service = CatalogService(sources=[], cache_base=tmp_path / "cache")
    with pytest.raises(ArtifactNotCachedError):
        service.download_artifact(entry, fetch=lambda _url: b"")


def test_update_remote_index_writes_cache_atomically(tmp_path: Path) -> None:
    index_bytes = json.dumps({"artifacts": []}).encode()
    service = CatalogService(
        sources=[
            CatalogSourceConfig(
                name="community", kind="remote", location="https://example.invalid/index.json"
            )
        ],
        cache_base=tmp_path / "cache",
    )
    path = service.update_remote_index("community", fetch=lambda _url: index_bytes)
    assert path.exists()
    assert path.read_bytes() == index_bytes

    # No leftover temp files.
    assert all(not p.name.startswith(".tmp-") for p in path.parent.iterdir())


def test_remote_source_used_only_after_update(tmp_path: Path) -> None:
    service = CatalogService(
        sources=[
            CatalogSourceConfig(
                name="community",
                kind="remote",
                location="https://example.invalid/index.json",
                priority=5,
            )
        ],
        cache_base=tmp_path / "cache",
    )
    merged, _ = service.load_all()
    assert merged == {}  # never fetched -> nothing available, no implicit network call

    data = b"\x01" * 8
    remote_dir = tmp_path / "remote-src"
    _write_local_source(remote_dir, "remote-fw", data)
    index_bytes = (remote_dir / "catalog.json").read_bytes()
    service.update_remote_index("community", fetch=lambda _url: index_bytes)
    # The update wrote catalog.json into the cache dir but not fw.bin; that's
    # fine, download_artifact() and its mirrors would resolve the bytes
    # separately. Here we only assert the index becomes visible after update.
    import shutil

    shutil.copy(remote_dir / "fw.bin", tmp_path / "cache" / "community" / "fw.bin")

    merged, _ = service.load_all()
    assert "remote-fw" in merged
