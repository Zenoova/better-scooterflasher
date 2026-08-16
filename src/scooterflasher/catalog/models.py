"""Typed configuration for catalog sources.

Kept separate from ``scooterflasher.domain`` because a source is
configuration (where to look), not a hardware/firmware fact.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, field_validator


class CatalogSourceConfig(BaseModel):
    """One configured catalog source.

    ``priority`` breaks ties when two sources both list the same
    ``artifact_id``: the highest-priority source wins, and every such
    collision is recorded as a visible conflict rather than silently
    resolved.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    kind: str  # "builtin" | "local" | "remote"
    location: str
    priority: int = 0
    enabled: bool = True

    @field_validator("kind")
    @classmethod
    def _valid_kind(cls, v: str) -> str:
        allowed = {"builtin", "local", "remote"}
        if v not in allowed:
            raise ValueError(f"kind must be one of {sorted(allowed)}")
        return v


class ArtifactConflict(BaseModel):
    """Two or more sources disagree about the same artifact_id."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    artifact_id: str
    winning_source: str
    losing_sources: tuple[str, ...]
    reason: str
