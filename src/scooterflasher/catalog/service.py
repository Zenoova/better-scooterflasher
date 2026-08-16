"""Merge multiple catalog sources with deterministic precedence and visible
conflict reporting; resolve and (on explicit request) download artifacts.
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Callable
from importlib import resources
from pathlib import Path

from scooterflasher.catalog.errors import ArtifactNotCachedError, ChecksumMismatchError
from scooterflasher.catalog.index import CatalogEntry, load_source_from_directory
from scooterflasher.catalog.models import ArtifactConflict, CatalogSourceConfig
from scooterflasher.catalog.transport import DEFAULT_MAX_BYTES, http_get

FetchFn = Callable[[str], bytes]


class CatalogService:
    def __init__(
        self,
        sources: list[CatalogSourceConfig],
        *,
        local_base: Path | None = None,
        cache_base: Path,
    ) -> None:
        self.sources = sources
        self.local_base = local_base
        self.cache_base = cache_base

    def _ordered_sources(self) -> list[CatalogSourceConfig]:
        # Highest priority first; ties broken by name for determinism.
        return sorted(
            (s for s in self.sources if s.enabled),
            key=lambda s: (-s.priority, s.name),
        )

    def _source_directory(self, source: CatalogSourceConfig) -> Path | None:
        if source.kind == "builtin":
            package_dir = resources.files("scooterflasher.catalog") / "builtin"
            with resources.as_file(package_dir) as path:
                return path
        if source.kind == "local":
            location = Path(source.location)
            if not location.is_absolute() and self.local_base is not None:
                location = self.local_base / location
            return location
        if source.kind == "remote":
            cache_dir = self.cache_base / source.name
            return cache_dir if cache_dir.exists() else None
        raise AssertionError(f"unknown source kind {source.kind!r}")

    def load_all(self) -> tuple[dict[str, CatalogEntry], list[ArtifactConflict]]:
        merged: dict[str, CatalogEntry] = {}
        conflicts: list[ArtifactConflict] = []

        for source in self._ordered_sources():
            directory = self._source_directory(source)
            if directory is None:
                continue
            entries = load_source_from_directory(source.name, directory)
            for entry in entries:
                existing = merged.get(entry.artifact.artifact_id)
                if existing is None:
                    merged[entry.artifact.artifact_id] = entry
                elif existing.artifact.sha256 != entry.artifact.sha256:
                    conflicts.append(
                        ArtifactConflict(
                            artifact_id=entry.artifact.artifact_id,
                            winning_source=existing.source_name,
                            losing_sources=(entry.source_name,),
                            reason=(
                                f"{existing.source_name!r} (priority "
                                f"{self._priority_of(existing.source_name)}) and "
                                f"{entry.source_name!r} (priority "
                                f"{self._priority_of(entry.source_name)}) both define "
                                f"{entry.artifact.artifact_id!r} with different sha256 hashes"
                            ),
                        )
                    )
        return merged, conflicts

    def _priority_of(self, source_name: str) -> int:
        return next(s.priority for s in self.sources if s.name == source_name)

    def update_remote_index(self, source_name: str, *, fetch: FetchFn = http_get) -> Path:
        source = next(
            (s for s in self.sources if s.name == source_name and s.kind == "remote"), None
        )
        if source is None:
            raise ValueError(f"no remote catalog source named {source_name!r}")

        data = fetch(source.location)
        cache_dir = self.cache_base / source.name
        cache_dir.mkdir(parents=True, exist_ok=True)

        tmp_path = cache_dir / f".tmp-{uuid.uuid4().hex}"
        tmp_path.write_bytes(data)
        final_path = cache_dir / "catalog.json"
        tmp_path.replace(final_path)  # atomic on the same filesystem
        return final_path

    def download_artifact(
        self,
        entry: CatalogEntry,
        *,
        fetch: FetchFn = http_get,
        max_bytes: int = DEFAULT_MAX_BYTES,
    ) -> Path:
        if entry.local_path is not None and entry.local_path.exists():
            return entry.local_path

        if not entry.download_url:
            raise ArtifactNotCachedError(
                f"artifact {entry.artifact.artifact_id!r} has no local file and no "
                "download_url; it cannot be resolved offline"
            )

        data = fetch(entry.download_url)
        if len(data) > max_bytes:
            raise ArtifactNotCachedError(
                f"downloaded {len(data)} bytes for {entry.artifact.artifact_id!r}, "
                f"exceeding max_bytes={max_bytes}"
            )
        digest = hashlib.sha256(data).hexdigest()
        if digest != entry.artifact.sha256:
            raise ChecksumMismatchError(
                f"downloaded artifact {entry.artifact.artifact_id!r} sha256={digest} "
                f"does not match catalog sha256={entry.artifact.sha256}"
            )

        dest_dir = self.cache_base / "artifacts" / entry.source_name
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"{entry.artifact.artifact_id}.bin"
        tmp_path = dest_dir / f".tmp-{uuid.uuid4().hex}"
        tmp_path.write_bytes(data)
        tmp_path.replace(dest)
        return dest
