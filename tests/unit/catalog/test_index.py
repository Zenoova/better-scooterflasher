from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scooterflasher.catalog.errors import CatalogParseError, ChecksumMismatchError
from scooterflasher.catalog.index import load_source_from_directory

ARTIFACT_BYTES = b"\x01\x02\x03\x04" * 10


def _write_catalog(directory: Path, *, sha256: str | None = None, size: int | None = None) -> None:
    firmware_path = directory / "fw.bin"
    firmware_path.write_bytes(ARTIFACT_BYTES)
    index = {
        "artifacts": [
            {
                "artifact_id": "test-fw-1.0.0",
                "version": "1.0.0",
                "compatible_model_ids": ["test-model"],
                "compatible_target_ids": ["test-target"],
                "region_kind": "firmware",
                "size_bytes": size if size is not None else len(ARTIFACT_BYTES),
                "sha256": sha256 or hashlib.sha256(ARTIFACT_BYTES).hexdigest(),
                "license": "unknown",
                "support_status": "experimental",
                "file": "fw.bin",
            }
        ]
    }
    (directory / "catalog.json").write_text(json.dumps(index))


def test_load_valid_local_catalog(tmp_path: Path) -> None:
    _write_catalog(tmp_path)
    entries = load_source_from_directory("local-test", tmp_path)
    assert len(entries) == 1
    entry = entries[0]
    assert entry.artifact.artifact_id == "test-fw-1.0.0"
    assert entry.artifact.origin == "local-test"  # source name always wins over file content
    assert entry.local_path == tmp_path / "fw.bin"


def test_missing_index_file_returns_empty_list(tmp_path: Path) -> None:
    assert load_source_from_directory("empty", tmp_path) == []


def test_wrong_sha256_is_rejected(tmp_path: Path) -> None:
    _write_catalog(tmp_path, sha256="0" * 64)
    with pytest.raises(ChecksumMismatchError):
        load_source_from_directory("local-test", tmp_path)


def test_wrong_declared_size_is_rejected(tmp_path: Path) -> None:
    _write_catalog(tmp_path, size=999999)
    with pytest.raises(CatalogParseError, match="size_bytes"):
        load_source_from_directory("local-test", tmp_path)


def test_missing_referenced_file_is_rejected(tmp_path: Path) -> None:
    _write_catalog(tmp_path)
    (tmp_path / "fw.bin").unlink()
    with pytest.raises(CatalogParseError, match="missing file"):
        load_source_from_directory("local-test", tmp_path)


def test_malformed_json_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "catalog.json").write_text("{not valid json")
    with pytest.raises(CatalogParseError):
        load_source_from_directory("local-test", tmp_path)


def test_invalid_artifact_schema_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "catalog.json").write_text(json.dumps({"artifacts": [{"artifact_id": "x"}]}))
    with pytest.raises(CatalogParseError, match="failed validation"):
        load_source_from_directory("local-test", tmp_path)


def test_multiple_mirrors_are_parsed_in_order(tmp_path: Path) -> None:
    index = {
        "artifacts": [
            {
                "artifact_id": "remote-fw-1.0.0",
                "version": "1.0.0",
                "compatible_model_ids": ["test-model"],
                "compatible_target_ids": ["test-target"],
                "region_kind": "firmware",
                "size_bytes": 4,
                "sha256": hashlib.sha256(b"\x00\x00\x00\x00").hexdigest(),
                "license": "unknown",
                "support_status": "experimental",
                "mirrors": [
                    "https://github.com/scooterhacking/firmware/raw/main/x.bin",
                    "https://mirror.example.com/x.bin",
                ],
            }
        ]
    }
    (tmp_path / "catalog.json").write_text(json.dumps(index))
    entries = load_source_from_directory("remote-test", tmp_path)
    assert entries[0].local_path is None
    assert entries[0].mirrors == (
        "https://github.com/scooterhacking/firmware/raw/main/x.bin",
        "https://mirror.example.com/x.bin",
    )


def test_mirrors_as_single_string_is_rejected(tmp_path: Path) -> None:
    index = {
        "artifacts": [
            {
                "artifact_id": "bad",
                "version": "1.0.0",
                "compatible_model_ids": ["test-model"],
                "compatible_target_ids": ["test-target"],
                "region_kind": "firmware",
                "size_bytes": 4,
                "sha256": "0" * 64,
                "license": "unknown",
                "support_status": "experimental",
                "mirrors": "https://example.com/x.bin",
            }
        ]
    }
    (tmp_path / "catalog.json").write_text(json.dumps(index))
    with pytest.raises(CatalogParseError, match="list of URLs"):
        load_source_from_directory("remote-test", tmp_path)
