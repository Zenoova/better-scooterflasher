"""Resolve and (on explicit request) download cataloged firmware."""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Callable
from importlib import resources
from pathlib import Path

from scooterflasher.catalog.entries import load_catalog_tree
from scooterflasher.catalog.errors import AllMirrorsFailedError, DownloadError, UnknownFirmwareError
from scooterflasher.catalog.models import FirmwareVersionEntry, ModelFirmwareCatalog
from scooterflasher.catalog.transport import DEFAULT_MAX_BYTES, http_get
from scooterflasher.domain.enums import FirmwareKind

FetchFn = Callable[[str], bytes]


def _bundled_entries_root() -> Path:
    package_dir = resources.files("scooterflasher.catalog") / "entries"
    with resources.as_file(package_dir) as path:
        return path


class CatalogService:
    def __init__(self, *, cache_base: Path, entries_root: Path | None = None) -> None:
        self.cache_base = cache_base
        self._entries_root = entries_root

    def load_all(self) -> dict[str, ModelFirmwareCatalog]:
        root = self._entries_root if self._entries_root is not None else _bundled_entries_root()
        return load_catalog_tree(root)

    def find(self, model_id: str, kind: FirmwareKind, version: str) -> FirmwareVersionEntry:
        catalogs = self.load_all()
        model_catalog = catalogs.get(model_id)
        if model_catalog is None:
            raise UnknownFirmwareError(f"no cataloged firmware for model_id {model_id!r}")
        for entry in model_catalog.versions:
            if entry.kind == kind and entry.version == version:
                return entry
        raise UnknownFirmwareError(
            f"model {model_id!r} has no {kind.value} version {version!r} in the catalog"
        )

    def download(
        self,
        model_id: str,
        kind: FirmwareKind,
        version: str,
        *,
        fetch: FetchFn = http_get,
        max_bytes: int = DEFAULT_MAX_BYTES,
    ) -> Path:
        entry = self.find(model_id, kind, version)

        dest_dir = self.cache_base / model_id
        dest = dest_dir / f"{kind.value}-{version}.bin"
        if dest.exists():
            return dest

        data: bytes | None = None
        failures: list[str] = []
        for url in entry.urls:
            try:
                candidate = fetch(url)
            except DownloadError as exc:
                failures.append(f"{url}: {exc}")
                continue
            if len(candidate) > max_bytes:
                failures.append(f"{url}: {len(candidate)} bytes exceeds max_bytes={max_bytes}")
                continue
            if entry.sha256 is not None:
                digest = hashlib.sha256(candidate).hexdigest()
                if digest != entry.sha256:
                    failures.append(
                        f"{url}: sha256={digest} does not match catalog sha256={entry.sha256}"
                    )
                    continue
            data = candidate
            break

        if data is None:
            raise AllMirrorsFailedError(
                f"every mirror failed for {model_id} {kind.value} {version}: " + "; ".join(failures)
            )

        dest_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = dest_dir / f".tmp-{uuid.uuid4().hex}"
        tmp_path.write_bytes(data)
        tmp_path.replace(dest)
        return dest
