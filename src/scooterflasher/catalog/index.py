"""Parse and validate a catalog index (a JSON/YAML list of firmware artifacts).

A remote source's index is only ever read from its local cache (populated
by an explicit ``catalogs update``download step) — this module never makes
a network request itself.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from scooterflasher.catalog.errors import CatalogParseError, ChecksumMismatchError
from scooterflasher.domain.models import FirmwareArtifact

INDEX_FILENAMES = ("catalog.json", "catalog.yaml", "catalog.yml")


@dataclass(frozen=True)
class CatalogEntry:
    artifact: FirmwareArtifact
    source_name: str
    local_path: Path | None = None
    mirrors: tuple[str, ...] = ()


def _load_raw(path: Path) -> Any:
    text = path.read_text(encoding="utf-8")
    try:
        if path.suffix == ".json":
            return json.loads(text)
        return yaml.safe_load(text)
    except (json.JSONDecodeError, yaml.YAMLError) as exc:
        raise CatalogParseError(f"{path}: {exc}") from exc


def find_index_file(directory: Path) -> Path | None:
    for name in INDEX_FILENAMES:
        candidate = directory / name
        if candidate.exists():
            return candidate
    return None


def parse_index(
    source_name: str, directory: Path, data: Any, *, verify_local_files: bool
) -> list[CatalogEntry]:
    if not isinstance(data, dict) or "artifacts" not in data:
        raise CatalogParseError(
            f"catalog index for source {source_name!r} must be an object with an 'artifacts' list"
        )

    entries: list[CatalogEntry] = []
    for i, raw in enumerate(data["artifacts"]):
        raw = dict(raw)
        file_rel = raw.pop("file", None)
        mirrors_raw = raw.pop("mirrors", None) or []
        if isinstance(mirrors_raw, str):
            raise CatalogParseError(
                f"source {source_name!r} artifact #{i}: 'mirrors' must be a list of URLs, "
                "not a single string"
            )
        mirrors = tuple(mirrors_raw)
        raw["origin"] = source_name

        try:
            artifact = FirmwareArtifact.model_validate(raw)
        except ValidationError as exc:
            raise CatalogParseError(
                f"source {source_name!r} artifact #{i} failed validation: {exc}"
            ) from exc

        local_path = (directory / file_rel) if file_rel else None
        if local_path is not None and verify_local_files:
            _verify_local_file(artifact, local_path)

        entries.append(
            CatalogEntry(
                artifact=artifact,
                source_name=source_name,
                local_path=local_path,
                mirrors=mirrors,
            )
        )
    return entries


def _verify_local_file(artifact: FirmwareArtifact, path: Path) -> None:
    if not path.exists():
        raise CatalogParseError(f"artifact {artifact.artifact_id!r} references missing file {path}")
    actual_size = path.stat().st_size
    if actual_size != artifact.size_bytes:
        raise CatalogParseError(
            f"artifact {artifact.artifact_id!r} declares size_bytes="
            f"{artifact.size_bytes} but {path} is {actual_size} bytes"
        )
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != artifact.sha256:
        raise ChecksumMismatchError(
            f"artifact {artifact.artifact_id!r}: {path} sha256={digest} "
            f"does not match declared sha256={artifact.sha256}"
        )


def load_source_from_directory(
    source_name: str, directory: Path, *, verify_local_files: bool = True
) -> list[CatalogEntry]:
    index_path = find_index_file(directory)
    if index_path is None:
        return []
    data = _load_raw(index_path)
    return parse_index(source_name, directory, data, verify_local_files=verify_local_files)
