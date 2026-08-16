"""Typed models for the bundled firmware catalog.

One YAML file per scooter model, grouped into brand folders under
``catalog/entries/`` (see that directory's README and
docs/firmware-catalogs.md). This is maintained in the repository itself —
there is no mechanism for a user to register their own catalog file; a
firmware not in this catalog is used via ``--write <region>=<path>``
instead, which is never persisted anywhere.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from scooterflasher.domain.enums import FirmwareKind
from scooterflasher.domain.version import SemanticVersion

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class FirmwareVersionEntry(BaseModel):
    """One downloadable version of one firmware kind for one model."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: FirmwareKind
    version: str
    urls: tuple[str, ...]
    sha256: str | None = None

    @field_validator("version")
    @classmethod
    def _valid_semver(cls, v: str) -> str:
        SemanticVersion.parse(v)  # raises InvalidVersion if malformed
        return v

    @field_validator("urls")
    @classmethod
    def _non_empty_urls(cls, v: tuple[str, ...]) -> tuple[str, ...]:
        if not v:
            raise ValueError("a firmware version entry needs at least one url")
        for url in v:
            if not url.startswith(("https://", "http://")):
                raise ValueError(f"url {url!r} must be http(s)")
        return v

    @field_validator("sha256")
    @classmethod
    def _valid_sha256(cls, v: str | None) -> str | None:
        if v is not None and not _SHA256_RE.match(v):
            raise ValueError(f"sha256 {v!r} must be 64 lowercase hex characters")
        return v

    @property
    def semantic_version(self) -> SemanticVersion:
        return SemanticVersion.parse(self.version)


class ModelFirmwareCatalog(BaseModel):
    """The full set of cataloged firmware for one scooter model."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    model_id: str
    name: str
    versions: tuple[FirmwareVersionEntry, ...]

    @model_validator(mode="after")
    def _no_duplicate_kind_version_pairs(self) -> ModelFirmwareCatalog:
        seen: set[tuple[FirmwareKind, str]] = set()
        for entry in self.versions:
            key = (entry.kind, entry.version)
            if key in seen:
                raise ValueError(
                    f"model {self.model_id!r} lists {entry.kind.value} {entry.version!r} "
                    "more than once"
                )
            seen.add(key)
        return self

    def latest(self, kind: FirmwareKind) -> FirmwareVersionEntry | None:
        candidates = [v for v in self.versions if v.kind == kind]
        if not candidates:
            return None
        return max(candidates, key=lambda v: v.semantic_version)
