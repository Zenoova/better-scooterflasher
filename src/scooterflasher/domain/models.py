"""Typed domain models: scooters, targets, MCUs, memory regions, firmware
artifacts, user-data layouts, and capabilities.

Nothing in this module touches a subprocess, the filesystem, or the network.
Every model validates itself on construction so an invalid registry profile
or artifact record fails fast, close to its source, rather than at some
later point deep in a flash operation.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from scooterflasher.domain.enums import (
    AdapterKind,
    Capability,
    RegionKind,
    SupportStatus,
)
from scooterflasher.domain.version import SemanticVersion

_SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _validate_slug(value: str, field_name: str = "identifier") -> str:
    if not _SLUG_RE.match(value):
        raise ValueError(
            f"{field_name} {value!r} must be a lowercase kebab-case slug (e.g. 'xiaomi-m365-pro-2')"
        )
    return value


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class MemoryRegion(_Model):
    """A named, addressed span of memory on a target (flash, UICR, ...)."""

    name: str
    kind: RegionKind
    start: int
    length: int
    description: str = ""
    writable: bool = True

    @field_validator("name")
    @classmethod
    def _slug_name(cls, v: str) -> str:
        return _validate_slug(v, "region name")

    @field_validator("start")
    @classmethod
    def _start_non_negative(cls, v: int) -> int:
        if v < 0:
            raise ValueError("region start address must be >= 0")
        return v

    @field_validator("length")
    @classmethod
    def _length_positive(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("region length must be > 0")
        return v

    @property
    def end(self) -> int:
        """Address one past the last byte of this region (exclusive)."""
        return self.start + self.length

    def overlaps(self, other: MemoryRegion) -> bool:
        return self.start < other.end and other.start < self.end

    def contains_range(self, start: int, length: int) -> bool:
        return start >= self.start and (start + length) <= self.end


class MCUVariant(_Model):
    """A microcontroller variant, independent of any specific scooter."""

    name: str
    family: str
    core: str
    flash_size_bytes: int
    ram_size_bytes: int
    page_size_bytes: int

    @field_validator("flash_size_bytes", "ram_size_bytes", "page_size_bytes")
    @classmethod
    def _positive(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("size fields must be > 0")
        return v


class Target(_Model):
    """One programmable target: an MCU plus its memory layout on a board."""

    id: str
    mcu: MCUVariant
    regions: tuple[MemoryRegion, ...]
    protocol: str = "swd"
    description: str = ""

    @field_validator("id")
    @classmethod
    def _slug_id(cls, v: str) -> str:
        return _validate_slug(v, "target id")

    @field_validator("regions")
    @classmethod
    def _non_empty_regions(cls, v: tuple[MemoryRegion, ...]) -> tuple[MemoryRegion, ...]:
        if not v:
            raise ValueError("target must declare at least one memory region")
        return v

    @model_validator(mode="after")
    def _no_overlaps_no_duplicate_names(self) -> Target:
        names = [r.name for r in self.regions]
        if len(names) != len(set(names)):
            raise ValueError(f"target {self.id!r} has duplicate region names: {names}")
        ordered = sorted(self.regions, key=lambda r: r.start)
        for a, b in zip(ordered, ordered[1:], strict=False):
            if a.overlaps(b):
                raise ValueError(
                    f"target {self.id!r} has overlapping regions "
                    f"{a.name!r} [{a.start:#x}, {a.end:#x}) and "
                    f"{b.name!r} [{b.start:#x}, {b.end:#x})"
                )
        return self

    def region(self, name: str) -> MemoryRegion:
        for r in self.regions:
            if r.name == name:
                return r
        raise KeyError(f"target {self.id!r} has no region named {name!r}")


class DetectionSignature(_Model):
    """A rule for recognising a model from readable device data.

    ``source`` names where the value is read from (e.g. ``"uicr.customer0"``
    or ``"userdata.model_id"``); ``pattern`` is a regular expression the
    extracted, hex- or ASCII-encoded value must fully match.
    """

    source: str
    pattern: str
    description: str = ""

    @field_validator("pattern")
    @classmethod
    def _valid_regex(cls, v: str) -> str:
        try:
            re.compile(v)
        except re.error as exc:
            raise ValueError(f"invalid detection pattern {v!r}: {exc}") from exc
        return v


class SerialNumberRule(_Model):
    """Where and how a device serial number is stored.

    ``target_id`` is required (not inferred) because a profile's targets
    routinely reuse the same region name (e.g. both an ESC and a BLE target
    have a ``userdata`` region) — without it, ``region`` alone would be
    ambiguous.
    """

    target_id: str
    region: str
    offset: int
    length: int
    encoding: str = "ascii"
    pattern: str | None = None

    @field_validator("offset")
    @classmethod
    def _offset_non_negative(cls, v: int) -> int:
        if v < 0:
            raise ValueError("serial number offset must be >= 0")
        return v

    @field_validator("length")
    @classmethod
    def _length_positive(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("serial number length must be > 0")
        return v

    @field_validator("pattern")
    @classmethod
    def _valid_regex(cls, v: str | None) -> str | None:
        if v is not None:
            try:
                re.compile(v)
            except re.error as exc:
                raise ValueError(f"invalid serial pattern {v!r}: {exc}") from exc
        return v


class CapabilityStatus(_Model):
    capability: Capability
    status: SupportStatus
    notes: str = ""


class AdapterConstraint(_Model):
    adapter: AdapterKind
    max_clock_khz: int | None = None
    status: SupportStatus = SupportStatus.EXPERIMENTAL
    notes: str = ""

    @field_validator("max_clock_khz")
    @classmethod
    def _clock_positive(cls, v: int | None) -> int | None:
        if v is not None and v <= 0:
            raise ValueError("max_clock_khz must be > 0 when set")
        return v


class ArtifactConstraint(_Model):
    """What ``firmware`` region an artifact must fit for this profile."""

    target_id: str
    region_name: str
    max_size_bytes: int | None = None
    allow_partial: bool = False

    @field_validator("max_size_bytes")
    @classmethod
    def _positive(cls, v: int | None) -> int | None:
        if v is not None and v <= 0:
            raise ValueError("max_size_bytes must be > 0 when set")
        return v


class ScooterProfile(_Model):
    """The complete, validated description of one supported scooter model."""

    schema_version: int = 1
    model_id: str
    display_name: str
    manufacturer: str
    aliases: tuple[str, ...] = ()
    targets: tuple[Target, ...]
    detection: tuple[DetectionSignature, ...] = ()
    serial_number_rule: SerialNumberRule | None = None
    capabilities: tuple[CapabilityStatus, ...] = ()
    adapter_constraints: tuple[AdapterConstraint, ...] = ()
    artifact_constraints: tuple[ArtifactConstraint, ...] = ()
    support_status: SupportStatus
    notes: str = ""

    @field_validator("model_id")
    @classmethod
    def _slug_model_id(cls, v: str) -> str:
        return _validate_slug(v, "model_id")

    @field_validator("aliases")
    @classmethod
    def _slug_aliases(cls, v: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(_validate_slug(a, "alias") for a in v)

    @field_validator("targets")
    @classmethod
    def _non_empty_targets(cls, v: tuple[Target, ...]) -> tuple[Target, ...]:
        if not v:
            raise ValueError("profile must declare at least one target")
        return v

    @model_validator(mode="after")
    def _no_duplicate_targets_or_capabilities(self) -> ScooterProfile:
        target_ids = [t.id for t in self.targets]
        if len(target_ids) != len(set(target_ids)):
            raise ValueError(f"profile {self.model_id!r} has duplicate target ids: {target_ids}")

        caps = [c.capability for c in self.capabilities]
        if len(caps) != len(set(caps)):
            raise ValueError(
                f"profile {self.model_id!r} declares the same capability more than once"
            )

        alias_overlap = set(self.aliases) & {self.model_id}
        if alias_overlap:
            raise ValueError(f"profile {self.model_id!r} lists its own model_id as an alias")

        known_target_ids = set(target_ids)
        for ac in self.artifact_constraints:
            if ac.target_id not in known_target_ids:
                raise ValueError(
                    f"profile {self.model_id!r} artifact_constraints references "
                    f"unknown target_id {ac.target_id!r}"
                )
            target = next(t for t in self.targets if t.id == ac.target_id)
            if ac.region_name not in {r.name for r in target.regions}:
                raise ValueError(
                    f"profile {self.model_id!r} artifact_constraints references "
                    f"unknown region {ac.region_name!r} on target {ac.target_id!r}"
                )

        if self.serial_number_rule is not None:
            rule = self.serial_number_rule
            if rule.target_id not in known_target_ids:
                raise ValueError(
                    f"profile {self.model_id!r} serial_number_rule references "
                    f"unknown target_id {rule.target_id!r}"
                )
            target = next(t for t in self.targets if t.id == rule.target_id)
            if rule.region not in {r.name for r in target.regions}:
                raise ValueError(
                    f"profile {self.model_id!r} serial_number_rule references "
                    f"unknown region {rule.region!r} on target {rule.target_id!r}"
                )

        return self

    def capability_status(self, capability: Capability) -> SupportStatus:
        for c in self.capabilities:
            if c.capability == capability:
                return c.status
        return SupportStatus.UNKNOWN


class FirmwareArtifact(_Model):
    """A single catalogued firmware/bootloader/softdevice/userdata binary.

    Where to actually fetch the bytes from (possibly several mirrors) is
    catalog-layer information, not a domain fact — see
    ``scooterflasher.catalog.index.CatalogEntry.mirrors``.
    """

    artifact_id: str
    origin: str
    version: str
    compatible_model_ids: tuple[str, ...]
    compatible_target_ids: tuple[str, ...]
    region_kind: RegionKind
    size_bytes: int
    sha256: str
    license: str
    support_status: SupportStatus
    signature: str | None = None
    notes: str = ""

    @field_validator("version")
    @classmethod
    def _valid_semver(cls, v: str) -> str:
        SemanticVersion.parse(v)  # raises InvalidVersion if malformed
        return v

    @field_validator("sha256")
    @classmethod
    def _valid_sha256(cls, v: str) -> str:
        if not _SHA256_RE.match(v):
            raise ValueError(f"sha256 {v!r} must be 64 lowercase hex characters")
        return v

    @field_validator("size_bytes")
    @classmethod
    def _positive_size(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("size_bytes must be > 0")
        return v

    @field_validator("compatible_model_ids", "compatible_target_ids")
    @classmethod
    def _non_empty(cls, v: tuple[str, ...]) -> tuple[str, ...]:
        if not v:
            raise ValueError("artifact must declare at least one compatible model/target")
        return v

    @property
    def semantic_version(self) -> SemanticVersion:
        return SemanticVersion.parse(self.version)


class UserDataFieldSpec(_Model):
    """One named field within a user-data (config/EEPROM-image) layout."""

    name: str
    offset: int
    length: int
    byte_order: str = "little"
    kind: str = "bytes"
    description: str = ""

    @field_validator("offset")
    @classmethod
    def _offset_non_negative(cls, v: int) -> int:
        if v < 0:
            raise ValueError("field offset must be >= 0")
        return v

    @field_validator("length")
    @classmethod
    def _length_positive(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("field length must be > 0")
        return v

    @field_validator("byte_order")
    @classmethod
    def _valid_byte_order(cls, v: str) -> str:
        if v not in ("little", "big"):
            raise ValueError("byte_order must be 'little' or 'big'")
        return v

    @field_validator("kind")
    @classmethod
    def _valid_kind(cls, v: str) -> str:
        allowed = {"ascii", "uint", "int", "bcd", "bytes", "bool"}
        if v not in allowed:
            raise ValueError(f"kind must be one of {sorted(allowed)}")
        return v

    @property
    def end(self) -> int:
        return self.offset + self.length


class UserDataLayout(_Model):
    """The full known layout of a target/family-specific user-data image."""

    layout_id: str
    total_length: int
    magic: str | None = None
    magic_offset: int | None = None
    fields: tuple[UserDataFieldSpec, ...]

    @field_validator("layout_id")
    @classmethod
    def _slug_layout_id(cls, v: str) -> str:
        return _validate_slug(v, "layout_id")

    @field_validator("total_length")
    @classmethod
    def _positive_length(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("total_length must be > 0")
        return v

    @field_validator("magic")
    @classmethod
    def _valid_magic_hex(cls, v: str | None) -> str | None:
        if v is not None and (len(v) % 2 != 0 or not re.match(r"^[0-9a-fA-F]+$", v)):
            raise ValueError("magic must be an even-length hex string")
        return v

    @model_validator(mode="after")
    def _fields_in_bounds_and_non_overlapping(self) -> UserDataLayout:
        if self.magic is not None and self.magic_offset is None:
            raise ValueError(f"layout {self.layout_id!r} sets magic but not magic_offset")

        names = [f.name for f in self.fields]
        if len(names) != len(set(names)):
            raise ValueError(f"layout {self.layout_id!r} has duplicate field names: {names}")

        for f in self.fields:
            if f.end > self.total_length:
                raise ValueError(
                    f"layout {self.layout_id!r} field {f.name!r} "
                    f"[{f.offset}, {f.end}) exceeds total_length={self.total_length}"
                )

        ordered = sorted(self.fields, key=lambda f: f.offset)
        for a, b in zip(ordered, ordered[1:], strict=False):
            if a.end > b.offset:
                raise ValueError(
                    f"layout {self.layout_id!r} fields {a.name!r} and {b.name!r} overlap"
                )
        return self
